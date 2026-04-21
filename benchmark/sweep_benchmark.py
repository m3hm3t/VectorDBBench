#!/usr/bin/env python3
"""
Custom benchmark harness for HNSW (pgvector) vs DiskANN (pg_diskann).
Produces ann-benchmarks style Pareto frontier data with per-query latencies.

Uses VectorDBBench datasets stored as parquet files on S3 (assets.zilliz.com/benchmark/).
Supports multiple datasets in a single run (each gets its own PG table and output subdir).

Run on the benchmark VM:
  python3 sweep_benchmark.py --config-only     # Print config then exit
  python3 sweep_benchmark.py                    # Run all ACTIVE_DATASETS
  python3 sweep_benchmark.py --datasets glove_1m gist_1m   # Run specific datasets
  python3 sweep_benchmark.py --skip-tune        # Skip PG tuning
  python3 sweep_benchmark.py --skip-load        # Skip data load (reuse table)
"""

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
import io
from io import StringIO
from pathlib import Path
from typing import Any

import struct
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

try:
    import psycopg2
    import psycopg2.extras
except ImportError:
    print("ERROR: psycopg2 not installed. Run: pip install psycopg2-binary")
    sys.exit(1)


# ═══════════════════════════════════════════════════════════════════════════════
#  Dataset Definitions  (VectorDBBench S3 parquet files)
# ═══════════════════════════════════════════════════════════════════════════════

COHERE_LARGE_DATASET = {
    "name":        "Cohere-Large-10M",
    "description": "Cohere 10M (768-dim, Cosine)",
    "dim":         768,
    "distance":    "cosine",
    "size":        10_000_000,
    "s3_bucket":   "assets.zilliz.com",
    "s3_prefix":   "benchmark/cohere_large_10m",
    "train_files": [f"shuffle_train-{str(i).rjust(2,'0')}-of-10.parquet" for i in range(10)],
    "test_file":   "test.parquet",
    "gt_file":     "neighbors.parquet",
    "gt_k":        100,    # ground truth has 100 neighbors per query
}

COHERE_MEDIUM_DATASET = {
    "name":        "Cohere-Medium-1M",
    "description": "Cohere 1M (768-dim, Cosine)",
    "dim":         768,
    "distance":    "cosine",
    "size":        1_000_000,
    "s3_bucket":   "assets.zilliz.com",
    "s3_prefix":   "benchmark/cohere_medium_1m",
    "train_files": ["shuffle_train.parquet"],
    "test_file":   "test.parquet",
    "gt_file":     "neighbors.parquet",
    "gt_k":        100,
}

BIOASQ_MEDIUM_DATASET = {
    "name":        "Bioasq-Medium-1M",
    "description": "Bioasq 1M (1024-dim, Cosine)",
    "dim":         1024,
    "distance":    "cosine",
    "size":        1_000_000,
    "s3_bucket":   "assets.zilliz.com",
    "s3_prefix":   "benchmark/bioasq_medium_1m",
    "train_files": ["shuffle_train.parquet"],
    "test_file":   "test.parquet",
    "gt_file":     "neighbors.parquet",
    "gt_k":        100,
}

GLOVE_MEDIUM_DATASET = {
    "name":        "Glove-Medium-1M",
    "description": "Glove 1M (200-dim, Cosine) — word embeddings",
    "dim":         200,
    "distance":    "cosine",
    "size":        1_000_000,
    "s3_bucket":   "assets.zilliz.com",
    "s3_prefix":   "benchmark/glove_medium_1m",
    "train_files": ["train.parquet"],
    "has_gt":      False,          # no pre-computed test/GT on S3
    "num_queries": 1000,           # sample this many queries from train
    "gt_k":        100,
}

GIST_MEDIUM_DATASET = {
    "name":        "GIST-Medium-1M",
    "description": "GIST 1M (960-dim, L2) — image descriptors",
    "dim":         960,
    "distance":    "l2",
    "size":        1_000_000,
    "s3_bucket":   "assets.zilliz.com",
    "s3_prefix":   "benchmark/gist_medium_1m",
    "train_files": ["train.parquet"],
    "has_gt":      False,          # no pre-computed test/GT on S3
    "num_queries": 1000,           # sample this many queries from train
    "gt_k":        100,
}

# ── All registered datasets (look up by short key) ──
ALL_DATASETS = {
    "cohere_1m":  COHERE_MEDIUM_DATASET,
    "cohere_10m": COHERE_LARGE_DATASET,
    "bioasq_1m":  BIOASQ_MEDIUM_DATASET,
    "glove_1m":   GLOVE_MEDIUM_DATASET,
    "gist_1m":    GIST_MEDIUM_DATASET,
}

# ── Active dataset(s) — set via --datasets flag; default for Round 8 ──
ACTIVE_DATASETS = [COHERE_MEDIUM_DATASET]


# ═══════════════════════════════════════════════════════════════════════════════
#  Configuration
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class IndexConfig:
    """One index build + search-sweep configuration."""
    name: str
    index_type: str              # "hnsw" or "diskann"
    build_params: dict           # e.g. {"m": 32, "ef_construction": 256}
    search_param_name: str       # GUC: "hnsw.ef_search" or "diskann.l_value_is"
    search_values: list          # sweep values
    extra_session_params: dict = field(default_factory=dict)
    reranking: bool = False      # PQ reranking: two-stage overfetch + rerank
    quantized_fetch_limit: int = 0  # overfetch LIMIT for PQ reranking stage


@dataclass
class BenchmarkConfig:
    """Full benchmark configuration."""

    # ─── Connection ───
    pg_host: str = "/tmp"
    pg_port: int = 5432
    pg_user: str = "postgres"
    pg_dbname: str = "vectordb"

    # ─── Dataset (overwritten per dataset in multi-dataset mode) ───
    dataset_name: str = ""
    dim: int = 0
    distance_metric: str = "cosine"
    k: int = 10

    # ─── Benchmark ───
    num_runs: int = 5
    warmup_queries: int = 1000
    concurrency_levels: list = field(default_factory=lambda: [1, 4, 8, 16, 32])
    concurrent_duration_s: int = 30  # seconds per concurrency level

    # ─── PG Tuning (applied via ALTER SYSTEM) ───
    # Optimized for Standard_D32s_v6: 32 vCPU, 128 GB RAM, NVMe SSD
    pg_tune: dict = field(default_factory=lambda: {
        # --- Memory (sized for 128 GB RAM) ---
        "shared_buffers":                   "32GB",    # 25% of RAM (was 64 GB = 50%, too aggressive)
        "effective_cache_size":             "96GB",    # 75% of RAM (was 192 GB — exceeded total RAM!)
        "work_mem":                         "1GB",     # more headroom for sort/hash (was 512 MB)
        "maintenance_work_mem":             "32GB",    # ~25% of RAM, good for index builds
        # --- Parallelism (32 vCPU) ---
        "max_worker_processes":             "32",
        "max_parallel_workers":             "32",
        "max_parallel_maintenance_workers": "28",
        "max_parallel_workers_per_gather":  "4",
        # --- I/O (NVMe SSD) ---
        "effective_io_concurrency":         "200",
        "random_page_cost":                 "1.1",
        # --- WAL (benchmark-only aggressive settings from BENCHMARK_RESULTS.md) ---
        "wal_level":                        "minimal",  # NEW: minimal WAL generation
        "max_wal_senders":                  "0",        # NEW: required for wal_level=minimal
        "synchronous_commit":               "off",      # NEW: skip fsync on commit
        "full_page_writes":                 "off",      # NEW: less WAL (benchmark-only, not crash safe)
        "max_wal_size":                     "4GB",
        "wal_buffers":                      "64MB",
        "checkpoint_timeout":               "900",
        # --- Huge Pages (requires sysctl vm.nr_hugepages=17000) ---
        "huge_pages":                       "on",       # was "try" with nr_hugepages=0 (no effect)
        # --- Misc ---
        "jit":                              "off",
    })

    # ─── Index Configurations ───
    indexes: list = field(default_factory=lambda: [
        IndexConfig(
            name="hnsw_m32",
            index_type="hnsw",
            build_params={"m": 32, "ef_construction": 256},
            search_param_name="hnsw.ef_search",
            search_values=[10, 20, 40, 64, 100, 128, 200, 256, 400, 512],
        ),
        IndexConfig(
            name="diskann_r32",
            index_type="diskann",
            build_params={"max_neighbors": 32, "l_value_ib": 200},
            search_param_name="diskann.l_value_is",
            search_values=[10, 20, 30, 50, 75, 100, 150, 200, 300, 400],
        ),
        IndexConfig(
            name="diskann_r64",
            index_type="diskann",
            build_params={"max_neighbors": 64, "l_value_ib": 200},
            search_param_name="diskann.l_value_is",
            search_values=[10, 20, 30, 50, 75, 100, 150, 200, 300, 400],
        ),
        IndexConfig(
            name="diskann_r32_ib400",
            index_type="diskann",
            build_params={"max_neighbors": 32, "l_value_ib": 400},
            search_param_name="diskann.l_value_is",
            search_values=[10, 20, 30, 50, 75, 100, 150, 200, 300, 400],
        ),
        IndexConfig(
            name="diskann_r64_ib400",
            index_type="diskann",
            build_params={"max_neighbors": 64, "l_value_ib": 400},
            search_param_name="diskann.l_value_is",
            search_values=[10, 20, 30, 50, 75, 100, 150, 200, 300, 400],
        ),
        IndexConfig(
            name="diskann_r32_no_prefetch",
            index_type="diskann",
            build_params={"max_neighbors": 32, "l_value_ib": 200},
            search_param_name="diskann.l_value_is",
            search_values=[10, 20, 30, 50, 75, 100, 150, 200, 300, 400],
            extra_session_params={"diskann.enable_neighbor_prefetch": "off"},
        ),
        IndexConfig(
            name="diskann_r64_no_prefetch",
            index_type="diskann",
            build_params={"max_neighbors": 64, "l_value_ib": 200},
            search_param_name="diskann.l_value_is",
            search_values=[10, 20, 30, 50, 75, 100, 150, 200, 300, 400],
            extra_session_params={"diskann.enable_neighbor_prefetch": "off"},
        ),
        # ── c-hot-path optimizations ON (prefetch OFF) ──
        IndexConfig(
            name="diskann_r32_c_hot_path",
            index_type="diskann",
            build_params={"max_neighbors": 32, "l_value_ib": 200},
            search_param_name="diskann.l_value_is",
            search_values=[10, 20, 30, 50, 75, 100, 150, 200, 300, 400],
            extra_session_params={
                "diskann.enable_neighbor_prefetch": "off",
                "diskann.enable_c_hot_path": "on",
            },
        ),
        IndexConfig(
            name="diskann_r64_c_hot_path",
            index_type="diskann",
            build_params={"max_neighbors": 64, "l_value_ib": 200},
            search_param_name="diskann.l_value_is",
            search_values=[10, 20, 30, 50, 75, 100, 150, 200, 300, 400],
            extra_session_params={
                "diskann.enable_neighbor_prefetch": "off",
                "diskann.enable_c_hot_path": "on",
            },
        ),
        # ── Spherical Quantized (SQ) with sq_bits=4 ──
        IndexConfig(
            name="diskann_r32_sq4",
            index_type="diskann",
            build_params={"max_neighbors": 32, "l_value_ib": 200,
                          "spherical_quantized": "true", "sq_bits": 4},
            search_param_name="diskann.l_value_is",
            search_values=[10, 20, 30, 50, 75, 100, 150, 200, 300, 400],
        ),
        IndexConfig(
            name="diskann_r64_sq4",
            index_type="diskann",
            build_params={"max_neighbors": 64, "l_value_ib": 200,
                          "spherical_quantized": "true", "sq_bits": 4},
            search_param_name="diskann.l_value_is",
            search_values=[10, 20, 30, 50, 75, 100, 150, 200, 300, 400],
        ),
        # ── Spherical Quantized (SQ) with sq_bits=4, prefetch OFF ──
        IndexConfig(
            name="diskann_r32_sq4_np",
            index_type="diskann",
            build_params={"max_neighbors": 32, "l_value_ib": 200,
                          "spherical_quantized": "true", "sq_bits": 4},
            search_param_name="diskann.l_value_is",
            search_values=[10, 20, 30, 50, 75, 100, 150, 200, 300, 400],
            extra_session_params={"diskann.enable_neighbor_prefetch": "off"},
        ),
        IndexConfig(
            name="diskann_r64_sq4_np",
            index_type="diskann",
            build_params={"max_neighbors": 64, "l_value_ib": 200,
                          "spherical_quantized": "true", "sq_bits": 4},
            search_param_name="diskann.l_value_is",
            search_values=[10, 20, 30, 50, 75, 100, 150, 200, 300, 400],
            extra_session_params={"diskann.enable_neighbor_prefetch": "off"},
        ),
    ])

    # ─── Output ───
    output_dir: str = "results_round6"
    table_name: str = "bench_vectors"
    data_dir: str = "data"

    # ─── pgenv paths ───
    pgenv_dir: str = ""

    def __post_init__(self):
        if not self.pgenv_dir:
            self.pgenv_dir = os.path.expanduser("~/.pgenv/pgsql")


# Distance-metric mappings: (index ops class, SQL operator)
DISTANCE_OPS = {
    "cosine": ("vector_cosine_ops", "<=>"),
    "l2":     ("vector_l2_ops",     "<->"),
    "ip":     ("vector_ip_ops",     "<#>"),
}


# ═══════════════════════════════════════════════════════════════════════════════
#  Helpers
# ═══════════════════════════════════════════════════════════════════════════════

def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def connect(cfg: BenchmarkConfig):
    return psycopg2.connect(
        host=cfg.pg_host,
        port=cfg.pg_port,
        user=cfg.pg_user,
        dbname=cfg.pg_dbname,
    )


def vec_to_str(v) -> str:
    """Convert numpy vector to PostgreSQL vector literal string."""
    return '[' + ','.join(f'{x:.8g}' for x in v) + ']'


def pg_ctl(cfg: BenchmarkConfig, action: str):
    """Run pg_ctl action (start, stop, restart, reload)."""
    cmd = [
        os.path.join(cfg.pgenv_dir, "bin", "pg_ctl"),
        "-D", os.path.join(cfg.pgenv_dir, "data"),
        action,
    ]
    if action in ("start", "restart"):
        cmd.extend(["-o", f"-p {cfg.pg_port}"])
        cmd.extend(["-l", os.path.join(cfg.pgenv_dir, "data", "logfile")])
    log(f"pg_ctl {action}...")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        log(f"pg_ctl {action} stderr: {result.stderr.strip()}")
        raise RuntimeError(f"pg_ctl {action} failed (rc={result.returncode})")
    log(f"pg_ctl {action} OK")
    if action in ("start", "restart"):
        for _ in range(60):
            try:
                conn = connect(cfg)
                conn.close()
                return
            except Exception:
                time.sleep(1)
        raise RuntimeError("PG did not become available within 60s after restart")


def format_bytes(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


# ═══════════════════════════════════════════════════════════════════════════════
#  Cohere Parquet Dataset Download & Loading
# ═══════════════════════════════════════════════════════════════════════════════

def _download_file(ds: dict, local_dir: str, filename: str) -> str:
    """Download a single file from S3 if not present. Returns local path."""
    local_path = os.path.join(local_dir, filename)
    if os.path.exists(local_path):
        fsize = os.path.getsize(local_path)
        log(f"  {filename} already downloaded ({format_bytes(fsize)})")
        return local_path

    s3_path = f"{ds['s3_bucket']}/{ds['s3_prefix']}/{filename}"
    log(f"  Downloading {filename} from s3://{s3_path} ...")

    try:
        import s3fs
        fs = s3fs.S3FileSystem(
            anon=True,
            client_kwargs={"region_name": "us-west-2"},
        )
        fs.get(s3_path, local_path)
    except Exception as e:
        # Use direct CDN URL (assets.zilliz.com fronts S3)
        https_url = (f"https://{ds['s3_bucket']}/"
                     f"{ds['s3_prefix']}/{filename}")
        log(f"  s3fs failed ({e}), trying curl: {https_url}")
        result = subprocess.run(
            ["curl", "-L", "-o", local_path, "--progress-bar", https_url],
            capture_output=False, timeout=3600,
        )
        if result.returncode != 0:
            raise RuntimeError(f"Download failed for {filename}")

    fsize = os.path.getsize(local_path)
    log(f"  Downloaded {filename} ({format_bytes(fsize)})")
    return local_path


def download_dataset(data_dir: str, ds: dict) -> dict:
    """Download dataset parquet files from S3 if not present.

    Returns dict with paths: {"train": [list of paths], "test": ..., "gt": ...}
    For datasets without pre-computed GT (has_gt=False), test and gt are None.
    """
    # Derive local dir from s3_prefix to avoid caching conflicts between datasets
    local_dir = os.path.join(data_dir, ds["s3_prefix"].replace("benchmark/", ""))
    log(f"  Local dir: {local_dir}")
    os.makedirs(local_dir, exist_ok=True)

    paths = {}

    # Train files (can be single or multiple shards)
    train_files = ds.get("train_files", [ds.get("train_file")])
    train_paths = []
    for tf in train_files:
        train_paths.append(_download_file(ds, local_dir, tf))
    paths["train"] = train_paths

    # Test + ground truth (only for datasets that have them on S3)
    if ds.get("has_gt", True):
        paths["test"] = _download_file(ds, local_dir, ds["test_file"])
        paths["gt"]   = _download_file(ds, local_dir, ds["gt_file"])
    else:
        paths["test"] = None
        paths["gt"]   = None
        log(f"  No pre-computed GT — will compute brute-force after loading")

    return paths


def compute_ground_truth(train_ids: np.ndarray, train_vecs: np.ndarray,
                         test_vecs: np.ndarray, distance: str, k: int = 100) -> np.ndarray:
    """Compute brute-force exact KNN ground truth.

    Args:
        train_ids:  (N,) original IDs
        train_vecs: (N, dim) base vectors
        test_vecs:  (Q, dim) query vectors
        distance:   "cosine", "l2", or "ip"
        k:          number of neighbors per query

    Returns:
        (Q, k) int64 array of ground truth neighbor IDs (original IDs)
    """
    Q = test_vecs.shape[0]
    N = train_vecs.shape[0]
    log(f"  Computing brute-force GT ({Q} queries × {N:,} vectors, {distance}) ...")
    t0 = time.time()

    gt = np.zeros((Q, k), dtype=np.int64)

    # Process in batches to limit memory usage
    batch_size = 100
    for start in range(0, Q, batch_size):
        end = min(start + batch_size, Q)
        q_batch = test_vecs[start:end]  # (B, dim)

        if distance == "cosine":
            # cosine distance = 1 - cosine_similarity
            # Normalize then compute dot product
            q_norm = q_batch / (np.linalg.norm(q_batch, axis=1, keepdims=True) + 1e-30)
            t_norm = train_vecs / (np.linalg.norm(train_vecs, axis=1, keepdims=True) + 1e-30)
            sims = q_norm @ t_norm.T          # (B, N) — higher = closer
            # argsort descending (most similar first)
            for i, row in enumerate(sims):
                top_k_idx = np.argpartition(-row, k)[:k]
                top_k_idx = top_k_idx[np.argsort(-row[top_k_idx])]
                gt[start + i] = train_ids[top_k_idx]
            del q_norm, t_norm, sims
        elif distance == "l2":
            # L2 distance — smaller = closer
            # ||q - t||^2 = ||q||^2 + ||t||^2 - 2 q·t
            q_sq = np.sum(q_batch ** 2, axis=1, keepdims=True)   # (B, 1)
            t_sq = np.sum(train_vecs ** 2, axis=1, keepdims=True).T  # (1, N)
            dists = q_sq + t_sq - 2 * (q_batch @ train_vecs.T)  # (B, N)
            for i, row in enumerate(dists):
                top_k_idx = np.argpartition(row, k)[:k]
                top_k_idx = top_k_idx[np.argsort(row[top_k_idx])]
                gt[start + i] = train_ids[top_k_idx]
            del q_sq, t_sq, dists
        elif distance == "ip":
            sims = q_batch @ train_vecs.T
            for i, row in enumerate(sims):
                top_k_idx = np.argpartition(-row, k)[:k]
                top_k_idx = top_k_idx[np.argsort(-row[top_k_idx])]
                gt[start + i] = train_ids[top_k_idx]
            del sims
        else:
            raise ValueError(f"Unknown distance metric: {distance}")

        if (start // batch_size) % 5 == 0:
            elapsed = time.time() - t0
            log(f"    GT progress: {end}/{Q} queries ({elapsed:.1f}s)")

    elapsed = time.time() - t0
    log(f"  GT computed in {elapsed:.1f}s")
    return gt


def load_dataset_all(paths: dict, ds: dict = None):
    """Load parquet dataset (supports multi-shard train files).

    For datasets with pre-computed GT (has_gt=True or paths['gt'] is not None):
        Loads train, test, and GT from parquet files.
    For datasets without GT (has_gt=False):
        Loads train vectors, samples queries from train, computes brute-force GT.

    Returns:
        train_ids:   (N,) int array — original IDs for base vectors
        train_vecs:  (N, dim) float32 — base vectors
        test_vecs:   (Q, dim) float32 — query vectors
        gt_neighbors: (Q, K) int array — ground truth neighbor IDs (original IDs)
    """
    log("Loading parquet files ...")

    # ── Train data (may be multiple shards) ──
    train_paths = paths["train"] if isinstance(paths["train"], list) else [paths["train"]]
    all_ids = []
    all_vecs = []
    for i, tp in enumerate(train_paths):
        log(f"  Reading train shard {i+1}/{len(train_paths)}: {tp} ...")
        df = pd.read_parquet(tp, columns=["id", "emb"])
        all_ids.append(df["id"].values)
        all_vecs.append(np.array(df["emb"].tolist(), dtype=np.float32))
        log(f"    {len(df):,} vectors")
        del df

    train_ids = np.concatenate(all_ids)
    train_vecs = np.concatenate(all_vecs)
    del all_ids, all_vecs
    log(f"  Train total: {train_vecs.shape[0]:,} vectors × {train_vecs.shape[1]}-dim")

    if paths.get("test") is not None and paths.get("gt") is not None:
        # ── Pre-computed test + GT ──
        log(f"  Reading {paths['test']} ...")
        test_df = pd.read_parquet(paths["test"], columns=["emb"])
        test_vecs = np.array(test_df["emb"].tolist(), dtype=np.float32)
        log(f"  Test:  {test_vecs.shape[0]:,} query vectors")
        del test_df

        log(f"  Reading {paths['gt']} ...")
        gt_df = pd.read_parquet(paths["gt"], columns=["neighbors_id"])
        gt_neighbors = np.array(gt_df["neighbors_id"].tolist(), dtype=np.int64)
        log(f"  GT:    {gt_neighbors.shape[0]:,} queries × {gt_neighbors.shape[1]} neighbors")
        del gt_df
    else:
        # ── No pre-computed GT: sample queries from train, compute brute-force ──
        num_q = ds.get("num_queries", 1000) if ds else 1000
        gt_k  = ds.get("gt_k", 100) if ds else 100
        distance = ds.get("distance", "cosine") if ds else "cosine"

        log(f"  Sampling {num_q} queries from train vectors ...")
        rng = np.random.RandomState(42)  # reproducible
        q_indices = rng.choice(len(train_ids), size=num_q, replace=False)
        test_vecs = train_vecs[q_indices].copy()
        log(f"  Test:  {test_vecs.shape[0]:,} query vectors (sampled from train)")

        # Compute brute-force ground truth (queries ARE in the corpus,
        # so the first neighbor of each query will be itself — that's fine,
        # it matches how the DB search will behave)
        gt_neighbors = compute_ground_truth(
            train_ids, train_vecs, test_vecs, distance, k=gt_k)
        log(f"  GT:    {gt_neighbors.shape[0]:,} queries × {gt_neighbors.shape[1]} neighbors")

    return train_ids, train_vecs, test_vecs, gt_neighbors


def load_test_only(paths: dict):
    """Load only test queries and ground truth (small, ~1000 queries).

    Used when streaming train data shard-by-shard into PG to avoid OOM
    on large datasets (e.g., 10M × 768-dim ≈ 29 GB).
    """
    log("Loading test + ground truth only ...")

    log(f"  Reading {paths['test']} ...")
    test_df = pd.read_parquet(paths["test"], columns=["emb"])
    test_vecs = np.array(test_df["emb"].tolist(), dtype=np.float32)
    log(f"  Test:  {test_vecs.shape[0]:,} query vectors")
    del test_df

    log(f"  Reading {paths['gt']} ...")
    gt_df = pd.read_parquet(paths["gt"], columns=["neighbors_id"])
    gt_neighbors = np.array(gt_df["neighbors_id"].tolist(), dtype=np.int64)
    log(f"  GT:    {gt_neighbors.shape[0]:,} queries × {gt_neighbors.shape[1]} neighbors")
    del gt_df

    return test_vecs, gt_neighbors


def streaming_load_data(conn, cfg: BenchmarkConfig, paths: dict, ds: dict = None):
    """Load train vectors shard-by-shard into PG using BINARY COPY.

    Uses PostgreSQL's binary COPY format to avoid slow Python text formatting.
    Each shard (~1M × 768-dim) is read from parquet, binary-encoded, COPYed
    to PG, then freed before the next shard. This avoids OOM for 10M+ datasets
    and is ~10-50x faster than text COPY.
    """
    train_paths = paths["train"] if isinstance(paths["train"], list) else [paths["train"]]
    expected_size = ds["size"] if ds else 0

    cur = conn.cursor()
    existing = ensure_table(conn, cfg.table_name, cfg.dim)
    if expected_size and existing >= expected_size:
        log(f"Table already has {existing:,} rows — skipping load")
        cur.close()
        return existing

    if existing > 0:
        log(f"Table has {existing:,} rows; truncating ...")
        cur.execute(f"TRUNCATE {cfg.table_name}")
        conn.commit()

    # Drop any leftover indexes from previous runs (DiskANN/HNSW indexes
    # make COPY extremely slow since every row triggers index updates)
    log("  Dropping existing indexes before bulk load ...")
    drop_all_indexes(conn, cfg.table_name)

    total_loaded = 0
    t0 = time.time()
    batch_size = 50_000  # larger batches OK with binary (no text overhead)

    # Pre-compute constant struct pieces
    dim = cfg.dim
    field_count = struct.pack('>h', 2)       # 2 fields per tuple
    id_len = struct.pack('>i', 4)            # integer = 4 bytes
    vec_data_len = 4 + dim * 4               # 2+2 bytes header + dim*4 bytes
    vec_len = struct.pack('>i', vec_data_len)
    vec_hdr = struct.pack('>HH', dim, 0)     # uint16 dim, uint16 unused=0

    # PGCOPY header (19 bytes)
    pgcopy_header = (
        b'PGCOPY\n\xff\r\n\x00'    # 11-byte signature
        + struct.pack('>I', 0)       # flags
        + struct.pack('>I', 0)       # header extension length
    )
    pgcopy_trailer = struct.pack('>h', -1)  # -1 = end of data

    for shard_idx, tp in enumerate(train_paths):
        log(f"  Shard {shard_idx+1}/{len(train_paths)}: {os.path.basename(tp)} ...")
        shard_t0 = time.time()

        df = pd.read_parquet(tp, columns=["id", "emb"])
        ids = df["id"].values.astype(np.int32)  # int32 for PG INTEGER
        vecs = np.array(df["emb"].tolist(), dtype=np.float32)
        n_shard = len(df)
        del df
        log(f"    {n_shard:,} vectors loaded into memory")

        # Convert to big-endian for PG binary format
        ids_be = ids.astype('>i4')
        vecs_be = vecs.astype('>f4')
        del ids, vecs  # free native-endian copies

        # Pre-build per-tuple prefix: field_count(2) + id_len(4) = 6 bytes
        # and mid-tuple: vec_len(4) + vec_hdr(4) = 8 bytes
        tuple_prefix = field_count + id_len
        tuple_mid = vec_len + vec_hdr

        for start in range(0, n_shard, batch_size):
            end = min(start + batch_size, n_shard)
            batch_n = end - start

            # Pre-convert batch to contiguous big-endian bytes
            ids_bytes = ids_be[start:end].tobytes()     # batch_n * 4 bytes
            vecs_bytes = vecs_be[start:end].tobytes()   # batch_n * dim * 4 bytes
            vec_row_bytes = dim * 4

            # Build binary tuples using bytearray for speed
            # Per tuple: 6(prefix) + 4(id) + 8(mid) + dim*4(vec) = 18 + dim*4
            tuple_size = 18 + vec_row_bytes
            data = bytearray(19 + batch_n * tuple_size + 2)  # header + tuples + trailer

            # Write header
            data[0:19] = pgcopy_header
            offset = 19

            for i in range(batch_n):
                data[offset:offset+6] = tuple_prefix
                offset += 6
                data[offset:offset+4] = ids_bytes[i*4:(i+1)*4]
                offset += 4
                data[offset:offset+8] = tuple_mid
                offset += 8
                v_off = i * vec_row_bytes
                data[offset:offset+vec_row_bytes] = vecs_bytes[v_off:v_off+vec_row_bytes]
                offset += vec_row_bytes

            # Write trailer
            data[offset:offset+2] = pgcopy_trailer
            offset += 2

            buf = io.BytesIO(bytes(data[:offset]))
            cur.copy_expert(
                f"COPY {cfg.table_name} (id, embedding) FROM STDIN WITH (FORMAT binary)",
                buf,
            )
            conn.commit()

        total_loaded += n_shard
        shard_elapsed = time.time() - shard_t0
        total_elapsed = time.time() - t0
        rate = total_loaded / max(total_elapsed, 0.001)
        log(f"    Shard done in {shard_elapsed:.0f}s  |  "
            f"Cumulative: {total_loaded:,} rows in {total_elapsed:.0f}s "
            f"({rate:,.0f} rows/s)")

        # Free shard memory before next one
        del ids_be, vecs_be
        import gc; gc.collect()

    elapsed = time.time() - t0
    log(f"  Total: {total_loaded:,} vectors in {elapsed:.1f}s  "
        f"({total_loaded / max(elapsed, 0.001):,.0f} rows/s)")

    log("VACUUM ANALYZE ...")
    conn.autocommit = True
    cur.execute(f"VACUUM ANALYZE {cfg.table_name}")
    conn.autocommit = False
    cur.close()
    return total_loaded


# ═══════════════════════════════════════════════════════════════════════════════
#  PG Tuning
# ═══════════════════════════════════════════════════════════════════════════════

def _setup_huge_pages(cfg: BenchmarkConfig):
    """Configure OS huge pages for shared_buffers if huge_pages=on."""
    if cfg.pg_tune.get("huge_pages", "try") != "on":
        return
    sb = cfg.pg_tune.get("shared_buffers", "32GB")
    # Parse shared_buffers to bytes
    sb_lower = sb.strip().lower()
    if sb_lower.endswith("gb"):
        sb_bytes = int(sb_lower[:-2]) * 1024 * 1024 * 1024
    elif sb_lower.endswith("mb"):
        sb_bytes = int(sb_lower[:-2]) * 1024 * 1024
    else:
        sb_bytes = int(sb_lower)
    # Each huge page = 2 MB; add 10% overhead for PG shared memory metadata
    num_pages = int(sb_bytes / (2 * 1024 * 1024) * 1.10)
    num_pages = max(num_pages, 1000)  # safety minimum
    log(f"Configuring huge pages: vm.nr_hugepages = {num_pages} "
        f"({num_pages * 2 / 1024:.1f} GB for {sb} shared_buffers)")
    try:
        result = subprocess.run(
            ["sudo", "sysctl", "-w", f"vm.nr_hugepages={num_pages}"],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0:
            log(f"  Huge pages set: {result.stdout.strip()}")
        else:
            log(f"  WARNING: sysctl failed: {result.stderr.strip()}")
            log("  Falling back to huge_pages = try")
            cfg.pg_tune["huge_pages"] = "try"
    except Exception as e:
        log(f"  WARNING: Could not set huge pages: {e}")
        log("  Falling back to huge_pages = try")
        cfg.pg_tune["huge_pages"] = "try"


def tune_postgres(cfg: BenchmarkConfig):
    """Apply PG tuning via ALTER SYSTEM and restart."""
    log("Applying PG tuning via ALTER SYSTEM ...")

    # Set up OS huge pages before PG restart (needs sudo)
    _setup_huge_pages(cfg)

    conn = connect(cfg)
    conn.autocommit = True
    cur = conn.cursor()

    # RESET role-level overrides for postgres to avoid surprises
    for param in ("maintenance_work_mem", "max_parallel_maintenance_workers",
                  "max_parallel_workers"):
        try:
            cur.execute(f"ALTER ROLE postgres RESET {param}")
        except Exception:
            pass

    needs_restart = False
    restart_params = {
        "shared_buffers", "huge_pages", "max_parallel_workers",
        "max_worker_processes", "wal_buffers", "wal_level",
        "max_wal_senders",
    }

    for param, value in cfg.pg_tune.items():
        try:
            cur.execute(f"ALTER SYSTEM SET {param} = %s", (value,))
            log(f"  ALTER SYSTEM SET {param} = {value}")
            if param in restart_params:
                needs_restart = True
        except Exception as e:
            log(f"  WARNING: Could not set {param}: {e}")

    cur.close()
    conn.close()

    if needs_restart:
        log("Restarting PG for new settings ...")
        pg_ctl(cfg, "restart")
    else:
        log("Reloading PG config ...")
        conn = connect(cfg)
        conn.autocommit = True
        conn.cursor().execute("SELECT pg_reload_conf()")
        conn.close()

    # Verify key settings
    conn = connect(cfg)
    cur = conn.cursor()
    log("Verified PG settings after tuning:")
    for param in cfg.pg_tune.keys():
        try:
            cur.execute(f"SHOW {param}")
            log(f"  {param:40s} = {cur.fetchone()[0]}")
        except Exception:
            pass  # some params (wal_level) may not be SHOWable in all contexts
    cur.close()
    conn.close()


# ═══════════════════════════════════════════════════════════════════════════════
#  Data Loading into PG
# ═══════════════════════════════════════════════════════════════════════════════

def ensure_table(conn, table_name: str, dim: int) -> int:
    """Create table if it doesn't exist; return current row count.
    If the table exists with a different dimension, drop and recreate it.
    """
    cur = conn.cursor()
    # Check if table exists and get its vector dimension
    cur.execute("""
        SELECT atttypmod FROM pg_attribute a
        JOIN pg_class c ON a.attrelid = c.oid
        WHERE c.relname = %s AND a.attname = 'embedding'
    """, (table_name,))
    row = cur.fetchone()

    if row is not None:
        existing_dim = row[0]
        if existing_dim != dim:
            log(f"Table dimension mismatch: existing={existing_dim}, needed={dim}. Dropping table.")
            cur.execute(f"DROP TABLE IF EXISTS {table_name} CASCADE")
            conn.commit()

    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
            id   INTEGER PRIMARY KEY,
            embedding vector({dim})
        )
    """)
    conn.commit()
    cur.execute(f"SELECT COUNT(*) FROM {table_name}")
    count = cur.fetchone()[0]
    cur.close()
    return count


def load_data(conn, cfg: BenchmarkConfig, ids: np.ndarray, vectors: np.ndarray):
    """Load vectors into PG using COPY. Uses original IDs from the dataset."""
    cur = conn.cursor()
    existing = ensure_table(conn, cfg.table_name, cfg.dim)
    if existing >= len(vectors):
        log(f"Table already has {existing:,} rows — skipping load")
        cur.close()
        return

    if existing > 0:
        log(f"Table has {existing:,} rows; truncating ...")
        cur.execute(f"TRUNCATE {cfg.table_name}")
        conn.commit()

    log(f"Loading {len(vectors):,} vectors via COPY ...")
    batch_size = 10_000
    total = len(vectors)
    t0 = time.time()

    for start in range(0, total, batch_size):
        end = min(start + batch_size, total)
        buf = StringIO()
        for i in range(start, end):
            buf.write(f"{int(ids[i])}\t{vec_to_str(vectors[i])}\n")
        buf.seek(0)
        cur.copy_from(buf, cfg.table_name, columns=('id', 'embedding'))
        conn.commit()

        if (start // batch_size) % 10 == 0:
            elapsed = time.time() - t0
            pct = end / total * 100
            rate = end / max(elapsed, 0.001)
            log(f"  {end:>10,} / {total:,}  ({pct:5.1f}%)  {rate:,.0f} rows/s")

    elapsed = time.time() - t0
    log(f"  Loaded {total:,} vectors in {elapsed:.1f}s  "
        f"({total / max(elapsed, 0.001):,.0f} rows/s)")

    log("VACUUM ANALYZE ...")
    conn.autocommit = True
    cur.execute(f"VACUUM ANALYZE {cfg.table_name}")
    conn.autocommit = False
    cur.close()


# ═══════════════════════════════════════════════════════════════════════════════
#  Index Operations
# ═══════════════════════════════════════════════════════════════════════════════

def drop_all_indexes(conn, table_name: str):
    """Drop every non-PK index on the table."""
    cur = conn.cursor()
    cur.execute("""
        SELECT indexname FROM pg_indexes
        WHERE tablename = %s AND indexname NOT LIKE '%%_pkey'
    """, (table_name,))
    for (name,) in cur.fetchall():
        log(f"  DROP INDEX {name}")
        cur.execute(f"DROP INDEX IF EXISTS {name}")
    conn.commit()
    cur.close()


def build_index(conn, cfg: BenchmarkConfig, idx_cfg: IndexConfig):
    """Build an index; returns (build_time_s, index_size_bytes, index_name)."""
    ops_class, _ = DISTANCE_OPS[cfg.distance_metric]
    # Include table name in index name to avoid cross-table collisions
    idx_name = f"idx_{cfg.table_name}_{idx_cfg.name}"

    with_clause = ', '.join(f"{k} = {v}" for k, v in idx_cfg.build_params.items())

    cur = conn.cursor()
    # Drop stale index with same name if it exists (from a previous run)
    cur.execute(f"DROP INDEX IF EXISTS {idx_name}")
    conn.commit()

    # Per-session build settings
    cur.execute(f"SET maintenance_work_mem = "
                f"'{cfg.pg_tune.get('maintenance_work_mem', '32GB')}'")
    cur.execute(f"SET max_parallel_maintenance_workers = "
                f"{cfg.pg_tune.get('max_parallel_maintenance_workers', '28')}")
    conn.commit()

    ddl = (f"CREATE INDEX {idx_name} ON {cfg.table_name} "
           f"USING {idx_cfg.index_type} (embedding {ops_class}) "
           f"WITH ({with_clause})")

    log(f"Building index:  {ddl}")
    t0 = time.time()
    cur.execute(ddl)
    conn.commit()
    build_time = time.time() - t0
    log(f"  Build time: {build_time:.1f}s")

    cur.execute(f"SELECT pg_relation_size('{idx_name}')")
    idx_size = cur.fetchone()[0]
    log(f"  Index size: {format_bytes(idx_size)}")

    cur.close()
    return build_time, idx_size, idx_name


# ═══════════════════════════════════════════════════════════════════════════════
#  Search Benchmarking
# ═══════════════════════════════════════════════════════════════════════════════

def run_search_sweep(conn, cfg: BenchmarkConfig, idx_cfg: IndexConfig,
                     query_strs: list[str], ground_truth: np.ndarray):
    """Sweep search params for one index; return list of per-param results.

    ground_truth: (Q, K) array of original IDs matching DB IDs.
    """
    _, dist_op = DISTANCE_OPS[cfg.distance_metric]
    if idx_cfg.reranking and idx_cfg.quantized_fetch_limit > 0:
        # Two-stage PQ reranking: overfetch with quantized vectors, rerank full
        sql_query = (
            f"SELECT i.id FROM ("
            f"SELECT id, embedding FROM {cfg.table_name} "
            f"ORDER BY embedding {dist_op} %s::vector "
            f"LIMIT {idx_cfg.quantized_fetch_limit}::int"
            f") i ORDER BY i.embedding {dist_op} %s::vector LIMIT %s::int"
        )
        pq_rerank = True
    else:
        sql_query = (f"SELECT id FROM {cfg.table_name} "
                     f"ORDER BY embedding {dist_op} %s::vector LIMIT %s")
        pq_rerank = False

    gt_k = min(cfg.k, ground_truth.shape[1])
    results = []

    for search_val in idx_cfg.search_values:
        log(f"  ── {idx_cfg.search_param_name} = {search_val} ──")

        cur = conn.cursor()
        cur.execute(f"SET {idx_cfg.search_param_name} = {search_val}")
        cur.execute("SET enable_seqscan = off")
        for guc, val in idx_cfg.extra_session_params.items():
            cur.execute(f"SET {guc} = {val}")
        conn.commit()

        # Verify index usage (first query)
        if pq_rerank:
            cur.execute(f"EXPLAIN {sql_query}",
                        (query_strs[0], query_strs[0], cfg.k))
        else:
            cur.execute(f"EXPLAIN {sql_query}", (query_strs[0], cfg.k))
        plan_lines = [row[0] for row in cur.fetchall()]
        uses_index = any("Index" in line for line in plan_lines)
        if not uses_index:
            log(f"    WARNING: query does not use index!  Plan:\n" +
                '\n'.join(f"      {l}" for l in plan_lines))

        # Warmup
        for i in range(min(cfg.warmup_queries, len(query_strs))):
            if pq_rerank:
                cur.execute(sql_query, (query_strs[i], query_strs[i], cfg.k))
            else:
                cur.execute(sql_query, (query_strs[i], cfg.k))
            cur.fetchall()

        # Benchmark runs
        run_results = []
        for run_idx in range(cfg.num_runs):
            latencies = []
            recall_hits = 0
            n_q = len(query_strs)

            t_run = time.time()
            for i in range(n_q):
                t0 = time.perf_counter()
                if pq_rerank:
                    cur.execute(sql_query,
                                (query_strs[i], query_strs[i], cfg.k))
                else:
                    cur.execute(sql_query, (query_strs[i], cfg.k))
                rows = cur.fetchall()
                t1 = time.perf_counter()

                latencies.append((t1 - t0) * 1000.0)          # ms
                # Both DB IDs and ground truth use original dataset IDs
                result_ids = {r[0] for r in rows}
                gt_set = set(ground_truth[i, :gt_k].tolist())
                recall_hits += len(result_ids & gt_set)

            total_time = time.time() - t_run
            qps = n_q / total_time
            recall = recall_hits / (n_q * gt_k)

            lat = np.array(latencies)
            run_data = {
                "qps":      round(qps, 1),
                "recall":   round(recall, 6),
                "p50_ms":   round(float(np.percentile(lat, 50)),  3),
                "p95_ms":   round(float(np.percentile(lat, 95)),  3),
                "p99_ms":   round(float(np.percentile(lat, 99)),  3),
                "p999_ms":  round(float(np.percentile(lat, 99.9)), 3),
                "mean_ms":  round(float(np.mean(lat)), 3),
            }
            run_results.append(run_data)
            log(f"    run {run_idx+1}/{cfg.num_runs}:  QPS={qps:,.0f}  "
                f"R@{gt_k}={recall:.4f}  "
                f"P50={run_data['p50_ms']:.2f}  P99={run_data['p99_ms']:.2f}ms")

        # Median across runs
        median = {}
        for key in run_results[0]:
            vals = [r[key] for r in run_results]
            median[key] = round(float(np.median(vals)), 6)

        results.append({
            "search_param_value": search_val,
            "runs":   run_results,
            "median": median,
        })
        log(f"    MEDIAN:  QPS={median['qps']:,.0f}  R@{gt_k}={median['recall']:.4f}  "
            f"P50={median['p50_ms']:.2f}  P99={median['p99_ms']:.2f}  "
            f"P99.9={median['p999_ms']:.2f}ms")
        cur.close()

    return results


# ═══════════════════════════════════════════════════════════════════════════════
#  Concurrent Search Benchmarking
# ═══════════════════════════════════════════════════════════════════════════════

def _concurrent_worker(cfg: BenchmarkConfig, idx_cfg: IndexConfig,
                       search_val: int, query_strs: list[str],
                       ground_truth: np.ndarray, stop_event: threading.Event,
                       results_list: list, lock: threading.Lock):
    """Worker thread: open own connection, run queries until stop_event is set."""
    _, dist_op = DISTANCE_OPS[cfg.distance_metric]
    gt_k = min(cfg.k, ground_truth.shape[1])

    if idx_cfg.reranking and idx_cfg.quantized_fetch_limit > 0:
        sql_query = (
            f"SELECT i.id FROM ("
            f"SELECT id, embedding FROM {cfg.table_name} "
            f"ORDER BY embedding {dist_op} %s::vector "
            f"LIMIT {idx_cfg.quantized_fetch_limit}::int"
            f") i ORDER BY i.embedding {dist_op} %s::vector LIMIT %s::int"
        )
        pq_rerank = True
    else:
        sql_query = (f"SELECT id FROM {cfg.table_name} "
                     f"ORDER BY embedding {dist_op} %s::vector LIMIT %s")
        pq_rerank = False

    conn = connect(cfg)
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute(f"SET {idx_cfg.search_param_name} = {search_val}")
    cur.execute("SET enable_seqscan = off")
    for guc, val in idx_cfg.extra_session_params.items():
        cur.execute(f"SET {guc} = {val}")

    n_q = len(query_strs)
    latencies = []
    recall_hits = 0
    count = 0
    qi = 0  # query index (wraps around)

    while not stop_event.is_set():
        t0 = time.perf_counter()
        if pq_rerank:
            cur.execute(sql_query, (query_strs[qi], query_strs[qi], cfg.k))
        else:
            cur.execute(sql_query, (query_strs[qi], cfg.k))
        rows = cur.fetchall()
        t1 = time.perf_counter()

        latencies.append((t1 - t0) * 1000.0)
        result_ids = {r[0] for r in rows}
        gt_set = set(ground_truth[qi, :gt_k].tolist())
        recall_hits += len(result_ids & gt_set)
        count += 1
        qi = (qi + 1) % n_q

    cur.close()
    conn.close()

    with lock:
        results_list.append({
            "count": count,
            "recall_hits": recall_hits,
            "latencies": latencies,
        })


def run_concurrent_sweep(cfg: BenchmarkConfig, idx_cfg: IndexConfig,
                         query_strs: list[str], ground_truth: np.ndarray):
    """Run concurrent QPS test for each (search_param, concurrency) pair.

    For each search param value, tests all concurrency levels.
    Each test runs for cfg.concurrent_duration_s seconds.

    Returns: list of dicts with per-search-param concurrent results.
    """
    gt_k = min(cfg.k, ground_truth.shape[1])
    all_concurrent = []

    for search_val in idx_cfg.search_values:
        param_results = {"search_param_value": search_val, "concurrency": {}}
        log(f"  ── {idx_cfg.search_param_name} = {search_val} (concurrent) ──")

        for c_level in cfg.concurrency_levels:
            stop_event = threading.Event()
            results_list = []
            lock = threading.Lock()

            threads = []
            t_start = time.time()
            for _ in range(c_level):
                t = threading.Thread(
                    target=_concurrent_worker,
                    args=(cfg, idx_cfg, search_val, query_strs,
                          ground_truth, stop_event, results_list, lock),
                )
                t.start()
                threads.append(t)

            time.sleep(cfg.concurrent_duration_s)
            stop_event.set()

            for t in threads:
                t.join(timeout=30)

            wall_time = time.time() - t_start

            # Aggregate across all threads
            total_queries = sum(r["count"] for r in results_list)
            total_recall_hits = sum(r["recall_hits"] for r in results_list)
            all_lats = []
            for r in results_list:
                all_lats.extend(r["latencies"])

            qps = total_queries / wall_time
            recall = total_recall_hits / (total_queries * gt_k) if total_queries > 0 else 0
            lat = np.array(all_lats) if all_lats else np.array([0.0])

            c_result = {
                "concurrency": c_level,
                "qps": round(qps, 1),
                "recall": round(recall, 6),
                "total_queries": total_queries,
                "wall_time_s": round(wall_time, 2),
                "p50_ms": round(float(np.percentile(lat, 50)), 3),
                "p95_ms": round(float(np.percentile(lat, 95)), 3),
                "p99_ms": round(float(np.percentile(lat, 99)), 3),
                "p999_ms": round(float(np.percentile(lat, 99.9)), 3),
                "mean_ms": round(float(np.mean(lat)), 3),
            }
            param_results["concurrency"][str(c_level)] = c_result

            log(f"    C={c_level:>3d}:  QPS={qps:,.0f}  R@{gt_k}={recall:.4f}  "
                f"P50={c_result['p50_ms']:.2f}  P99={c_result['p99_ms']:.2f}ms  "
                f"({total_queries:,} queries in {wall_time:.1f}s)")

        all_concurrent.append(param_results)

    return all_concurrent


# ═══════════════════════════════════════════════════════════════════════════════
#  Config Display
# ═══════════════════════════════════════════════════════════════════════════════

def print_config(cfg: BenchmarkConfig, base_shape=None, query_shape=None,
                 gt_shape=None):
    sep = "=" * 72
    print(f"\n{sep}")
    print("  BENCHMARK CONFIGURATION")
    print(sep)

    print(f"\n  PostgreSQL")
    print(f"    host/port/db   : {cfg.pg_host}:{cfg.pg_port} / {cfg.pg_dbname}")
    print(f"    user           : {cfg.pg_user}")
    print(f"    pgenv dir      : {cfg.pgenv_dir}")

    print(f"\n  Dataset: {cfg.dataset_name}")
    print(f"    distance       : {cfg.distance_metric}")
    if base_shape:
        n, d = base_shape
        print(f"    base vectors   : {n:,} × {d}-dim  "
              f"({n * d * 4 / 1024**2:,.0f} MB)")
    if query_shape:
        print(f"    query vectors  : {query_shape[0]:,}")
    if gt_shape:
        print(f"    ground truth   : {gt_shape[0]:,} queries × {gt_shape[1]} neighbors")
    print(f"    top-K          : {cfg.k}")
    print(f"    data type      : VectorDBBench parquet  (float32)")

    print(f"\n  Benchmark Runs")
    print(f"    runs/point     : {cfg.num_runs}  (median taken)")
    print(f"    warmup queries : {cfg.warmup_queries:,}")
    print(f"    concurrency    : {cfg.concurrency_levels}")
    print(f"    conc. duration : {cfg.concurrent_duration_s}s per level")

    print(f"\n  PG Tuning (ALTER SYSTEM)")
    for k, v in cfg.pg_tune.items():
        print(f"    {k:40s} = {v}")

    print(f"\n  Index Configurations")
    for idx in cfg.indexes:
        print(f"\n    ┌─ {idx.name}  (type={idx.index_type})")
        print(f"    │  build params  : {idx.build_params}")
        print(f"    │  search GUC    : {idx.search_param_name}")
        print(f"    │  sweep values  : {idx.search_values}")
        if idx.extra_session_params:
            print(f"    │  extra GUCs    : {idx.extra_session_params}")
        if idx.reranking:
            print(f"    │  PQ reranking  : fetch_limit={idx.quantized_fetch_limit}")
        print(f"    └─")

    n_q = query_shape[0] if query_shape else 10000
    total_pts  = sum(len(i.search_values) for i in cfg.indexes)
    total_runs = total_pts * cfg.num_runs
    total_q    = total_runs * n_q
    est_qps    = 3_000
    est_q_min  = total_q / est_qps / 60
    est_build  = len(cfg.indexes) * 3
    est_total  = est_q_min + est_build + 5

    print(f"\n  Estimated Workload")
    print(f"    sweep points   : {total_pts}")
    print(f"    total runs     : {total_runs}")
    print(f"    total queries  : {total_q:,}")
    print(f"    est. time      : ~{est_total:.0f} min  "
          f"(queries ~{est_q_min:.0f}m + builds ~{est_build}m + download ~5m)")

    print(f"\n  Output directory : {cfg.output_dir}")
    print(sep + "\n")


# ═══════════════════════════════════════════════════════════════════════════════
#  Summary Table
# ═══════════════════════════════════════════════════════════════════════════════

def print_summary(all_results: dict):
    """Print a compact summary table to stdout."""
    # Serial results
    hdr = (f"{'Algorithm':<16} {'Param':>8} {'QPS':>8} {'Recall':>8} "
           f"{'P50ms':>8} {'P95ms':>8} {'P99ms':>8} {'P999ms':>8}")
    sep = "-" * len(hdr)
    print(f"\n{sep}")
    print("SERIAL RESULTS")
    print(sep)
    print(hdr)
    print(sep)
    for idx_name, idx_data in all_results["indexes"].items():
        for sr in idx_data["search_results"]:
            m = sr["median"]
            print(f"{idx_name:<16} {sr['search_param_value']:>8} "
                  f"{m['qps']:>8.0f} {m['recall']:>8.4f} "
                  f"{m['p50_ms']:>8.2f} {m['p95_ms']:>8.2f} "
                  f"{m['p99_ms']:>8.2f} {m['p999_ms']:>8.2f}")
    print(sep)

    # Concurrent results
    has_concurrent = any("concurrent_results" in d
                         for d in all_results["indexes"].values())
    if has_concurrent:
        hdr2 = (f"{'Algorithm':<16} {'Param':>8} {'Conc':>6} {'QPS':>8} "
                f"{'Recall':>8} {'P50ms':>8} {'P99ms':>8} {'Queries':>10}")
        sep2 = "-" * len(hdr2)
        print(f"\n{sep2}")
        print("CONCURRENT RESULTS")
        print(sep2)
        print(hdr2)
        print(sep2)
        for idx_name, idx_data in all_results["indexes"].items():
            for cr in idx_data.get("concurrent_results", []):
                for c_str, m in sorted(cr["concurrency"].items(),
                                       key=lambda x: int(x[0])):
                    print(f"{idx_name:<16} {cr['search_param_value']:>8} "
                          f"{m['concurrency']:>6} {m['qps']:>8.0f} "
                          f"{m['recall']:>8.4f} {m['p50_ms']:>8.2f} "
                          f"{m['p99_ms']:>8.2f} {m['total_queries']:>10,}")
        print(sep2)

    print("\nBuild Summary:")
    for idx_name, idx_data in all_results["indexes"].items():
        print(f"  {idx_name:<16}  build={idx_data['build_time_s']:.1f}s  "
              f"size={format_bytes(idx_data['index_size_bytes'])}")
    print()


# ═══════════════════════════════════════════════════════════════════════════════
#  Main
# ═══════════════════════════════════════════════════════════════════════════════

def run_one_dataset(ds: dict, cfg: BenchmarkConfig, args) -> str:
    """Run the full benchmark pipeline for a single dataset.

    Returns the path to the per-dataset results JSON.
    """
    # ── Derive per-dataset names ──────────────────────────────────────
    ds_slug = ds["s3_prefix"].replace("benchmark/", "")   # e.g. "glove_medium_1m"
    ds_output_dir = os.path.join(args.output_dir, ds_slug)
    ds_table_name = f"bench_{ds_slug}"                    # e.g. "bench_glove_medium_1m"

    cfg.dataset_name    = ds["name"]
    cfg.dim             = ds["dim"]
    cfg.distance_metric = ds["distance"]
    cfg.output_dir      = ds_output_dir
    cfg.table_name      = ds_table_name

    log(f"\n{'#' * 70}")
    log(f"  DATASET: {ds['name']}  ({ds['dim']}-dim, {ds['distance']})")
    log(f"  Output:  {ds_output_dir}")
    log(f"  Table:   {ds_table_name}")
    log(f"{'#' * 70}")

    os.makedirs(ds_output_dir, exist_ok=True)

    # ── 1. Download dataset ────────────────────────────────────────────
    log(f"Downloading {ds['name']} dataset ...")
    paths = download_dataset(cfg.data_dir, ds)

    # Determine whether to use streaming (shard-by-shard) load.
    use_streaming = ds["size"] > 5_000_000

    if use_streaming:
        test_vecs, gt_neighbors = load_test_only(paths)
        n_base = ds["size"]
        n_queries = test_vecs.shape[0]

        print_config(cfg, base_shape=(n_base, cfg.dim), query_shape=test_vecs.shape,
                     gt_shape=gt_neighbors.shape)

        if not args.skip_load:
            conn = connect(cfg)
            streaming_load_data(conn, cfg, paths, ds=ds)
            conn.close()
        else:
            log("Skipping data load (--skip-load)")
            conn = connect(cfg)
            n = ensure_table(conn, cfg.table_name, cfg.dim)
            conn.close()
            log(f"Existing table has {n:,} rows")
    else:
        train_ids, train_vecs, test_vecs, gt_neighbors = load_dataset_all(paths, ds=ds)
        cfg.dim = train_vecs.shape[1]
        n_base = train_vecs.shape[0]
        n_queries = test_vecs.shape[0]

        print_config(cfg, base_shape=train_vecs.shape, query_shape=test_vecs.shape,
                     gt_shape=gt_neighbors.shape)

        if not args.skip_load:
            conn = connect(cfg)
            load_data(conn, cfg, train_ids, train_vecs)
            conn.close()
        else:
            log("Skipping data load (--skip-load)")
            conn = connect(cfg)
            n = ensure_table(conn, cfg.table_name, cfg.dim)
            conn.close()
            log(f"Existing table has {n:,} rows")

        del train_vecs
        del train_ids

    # Truncate ground truth to K
    gt_k = min(cfg.k, gt_neighbors.shape[1])
    ground_truth = gt_neighbors[:, :gt_k]
    del gt_neighbors

    # Pre-compute query strings
    log("Pre-formatting query vectors ...")
    query_strs = [vec_to_str(q) for q in test_vecs]
    log(f"  {len(query_strs):,} queries formatted")
    del test_vecs

    # ── 2. Benchmark each index ──────────────────────────────────────────
    results_path = os.path.join(ds_output_dir, "benchmark_results.json")
    all_results: dict[str, Any] = {"config": {}, "indexes": {}}
    if os.path.exists(results_path):
        try:
            with open(results_path) as f:
                all_results = json.load(f)
            log(f"Loaded partial results from {results_path}")
        except Exception:
            pass

    all_results["config"] = {
        "dataset": cfg.dataset_name,
        "num_vectors": n_base, "dim": cfg.dim,
        "num_queries": n_queries, "k": cfg.k,
        "distance_metric": cfg.distance_metric,
        "num_runs": cfg.num_runs, "warmup_queries": cfg.warmup_queries,
        "pg_tune": cfg.pg_tune,
    }

    indexes_to_run = cfg.indexes
    if args.indexes:
        indexes_to_run = [i for i in cfg.indexes if i.name in args.indexes]
        log(f"Running subset of indexes: {[i.name for i in indexes_to_run]}")

    for idx_cfg in indexes_to_run:
        if idx_cfg.name in all_results["indexes"]:
            existing = all_results["indexes"][idx_cfg.name]
            if len(existing.get("search_results", [])) == len(idx_cfg.search_values):
                log(f"Skipping {idx_cfg.name} — already completed in results file")
                continue

        log(f"\n{'=' * 60}")
        log(f"  Benchmarking:  {idx_cfg.name}")
        log(f"{'=' * 60}")

        conn = connect(cfg)
        conn.autocommit = False

        drop_all_indexes(conn, cfg.table_name)

        build_time, idx_size, idx_name = build_index(conn, cfg, idx_cfg)

        search_results = run_search_sweep(
            conn, cfg, idx_cfg, query_strs, ground_truth)

        concurrent_results = []
        if cfg.concurrency_levels:
            conn.close()
            log(f"\n  Concurrent sweep for {idx_cfg.name} "
                f"(levels={cfg.concurrency_levels}, "
                f"{cfg.concurrent_duration_s}s each)")
            concurrent_results = run_concurrent_sweep(
                cfg, idx_cfg, query_strs, ground_truth)
            conn = connect(cfg)
        else:
            log(f"  Skipping concurrent sweep (no concurrency_levels configured)")

        all_results["indexes"][idx_cfg.name] = {
            "index_type":        idx_cfg.index_type,
            "build_params":      idx_cfg.build_params,
            "build_time_s":      round(build_time, 2),
            "index_size_bytes":  idx_size,
            "index_size_mb":     round(idx_size / 1024**2, 1),
            "search_param_name": idx_cfg.search_param_name,
            "extra_session_params": idx_cfg.extra_session_params,
            "reranking":         idx_cfg.reranking,
            "quantized_fetch_limit": idx_cfg.quantized_fetch_limit,
            "search_results":    search_results,
            "concurrent_results": concurrent_results,
        }

        with open(results_path, 'w') as f:
            json.dump(all_results, f, indent=2, default=str)
        log(f"Results saved → {results_path}")
        conn.close()

    # ── 3. Summary ───────────────────────────────────────────────────────
    print_summary(all_results)

    with open(results_path, 'w') as f:
        json.dump(all_results, f, indent=2, default=str)
    log(f"Final results → {results_path}")
    log(f"Dataset {ds['name']} complete!")
    return results_path


def main():
    ap = argparse.ArgumentParser(description="HNSW vs DiskANN sweep benchmark")
    ap.add_argument("--config-only", action="store_true",
                    help="Print configuration and exit")
    ap.add_argument("--skip-tune",   action="store_true",
                    help="Skip ALTER SYSTEM PG tuning")
    ap.add_argument("--skip-load",   action="store_true",
                    help="Skip data loading (reuse existing table)")
    ap.add_argument("--output-dir",  default="results_round8")
    ap.add_argument("--num-runs",    type=int, default=5)
    ap.add_argument("--indexes",     nargs="*", default=None,
                    help="Run only these index names (default: all)")
    ap.add_argument("--datasets",    nargs="*", default=None,
                    help=f"Dataset keys to run (default: all in ACTIVE_DATASETS). "
                         f"Available: {', '.join(ALL_DATASETS.keys())}")
    args = ap.parse_args()

    # Resolve which datasets to run
    if args.datasets:
        datasets = []
        for key in args.datasets:
            if key not in ALL_DATASETS:
                print(f"ERROR: Unknown dataset '{key}'. "
                      f"Available: {', '.join(ALL_DATASETS.keys())}")
                sys.exit(1)
            datasets.append(ALL_DATASETS[key])
    else:
        datasets = ACTIVE_DATASETS

    cfg = BenchmarkConfig()
    cfg.num_runs = args.num_runs

    if args.config_only:
        for ds in datasets:
            cfg.dataset_name = ds["name"]
            cfg.dim = ds["dim"]
            cfg.distance_metric = ds["distance"]
            print_config(cfg)
            print()
        sys.exit(0)

    os.makedirs(args.output_dir, exist_ok=True)
    os.makedirs(cfg.data_dir, exist_ok=True)

    # ── PG tuning (once for all datasets) ─────────────────────────────
    if not args.skip_tune:
        tune_postgres(cfg)
    else:
        log("Skipping PG tuning (--skip-tune)")

    # ── Run each dataset sequentially ─────────────────────────────────
    completed = []
    for ds in datasets:
        result_path = run_one_dataset(ds, cfg, args)
        completed.append((ds["name"], result_path))

    # ── Final summary ─────────────────────────────────────────────────
    log(f"\n{'=' * 70}")
    log(f"  ALL DATASETS COMPLETE  ({len(completed)} datasets)")
    log(f"{'=' * 70}")
    for name, path in completed:
        log(f"  {name:30s} → {path}")
    log("Benchmark complete!")


if __name__ == "__main__":
    main()
