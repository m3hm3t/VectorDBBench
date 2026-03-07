#!/usr/bin/env python3
"""
DiskANN Profiling Benchmark — Round 3 Rerun with Linux perf

Profiles HNSW vs DiskANN at 3 recall-matched operating points using
Linux perf to identify CPU/memory bottlenecks.

Recall Bands (from Round 3 Cohere-1M data):
  ~0.978: HNSW ef=40,   DA-r32 L=75,   DA-r64 L=30
  ~0.992: HNSW ef=100,  DA-r32 L=150,  DA-r64 L=75
  ~0.997: HNSW ef=200,  DA-r32 L=400,  DA-r64 L=200

Phase 1: perf stat  — hardware counters for all 9 config points (~30 min)
Phase 2: perf record + FlameGraph — call-graph profiling at ~0.992 band (~1 hr)

Usage:
  python3 perf_profile_benchmark.py                         # Full run (Phase 1 + 2)
  python3 perf_profile_benchmark.py --phase 1               # Phase 1 only
  python3 perf_profile_benchmark.py --phase 2               # Phase 2 only
  python3 perf_profile_benchmark.py --skip-load              # Reuse existing table
  python3 perf_profile_benchmark.py --skip-tune              # Skip PG tuning
  python3 perf_profile_benchmark.py --skip-build             # Skip index builds (reuse)
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any

import numpy as np

try:
    import psycopg2
    import psycopg2.extras
except ImportError:
    print("ERROR: psycopg2 not installed. Run: pip install psycopg2-binary")
    sys.exit(1)


# ═══════════════════════════════════════════════════════════════════════════════
#  Configuration
# ═══════════════════════════════════════════════════════════════════════════════

DATASET = {
    "name":        "Cohere-Medium-1M",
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

# ── Recall-matched profiling points ──────────────────────────────────────

# Each entry: (index_name, search_param_value, expected_recall_band)
PROFILE_POINTS = {
    # Band ~0.978: mid-range recall
    "band_0.978": [
        ("hnsw_m32",    40,  "~0.978"),
        ("diskann_r32", 75,  "~0.977"),
        ("diskann_r64", 30,  "~0.981"),
    ],
    # Band ~0.992: typical production operating point
    "band_0.992": [
        ("hnsw_m32",    100, "~0.992"),
        ("diskann_r32", 150, "~0.989"),
        ("diskann_r64", 75,  "~0.992"),
    ],
    # Band ~0.997: high-recall regime
    "band_0.997": [
        ("hnsw_m32",    200, "~0.997"),
        ("diskann_r32", 400, "~0.995"),
        ("diskann_r64", 200, "~0.997"),
    ],
}

# Phase 2 deep-dive: profile only the ~0.992 band
PHASE2_BAND = "band_0.992"

# ── Index configurations ────────────────────────────────────────────────

INDEX_CONFIGS = {
    "hnsw_m32": {
        "index_type":       "hnsw",
        "build_params":     {"m": 32, "ef_construction": 256},
        "search_param_name": "hnsw.ef_search",
        "ops_class":        "vector_cosine_ops",
    },
    "diskann_r32": {
        "index_type":       "diskann",
        "build_params":     {"max_neighbors": 32, "l_value_ib": 200},
        "search_param_name": "diskann.l_value_is",
        "ops_class":        "vector_cosine_ops",
    },
    "diskann_r64": {
        "index_type":       "diskann",
        "build_params":     {"max_neighbors": 64, "l_value_ib": 200},
        "search_param_name": "diskann.l_value_is",
        "ops_class":        "vector_cosine_ops",
    },
}

# ── perf events to collect ──────────────────────────────────────────────

PERF_STAT_EVENTS = [
    "cycles",
    "instructions",
    "cache-references",
    "cache-misses",
    "LLC-loads",
    "LLC-load-misses",
    "dTLB-loads",
    "dTLB-load-misses",
    "iTLB-loads",
    "iTLB-load-misses",
    "branches",
    "branch-misses",
    "L1-dcache-loads",
    "L1-dcache-load-misses",
    "task-clock",
    "context-switches",
    "cpu-migrations",
    "page-faults",
]

# perf record frequency (samples/sec)
PERF_RECORD_FREQ = 999

# Duration for each profiling window (seconds)
PERF_STAT_DURATION = 15
PERF_RECORD_DURATION = 20

# Number of query runs for QPS/recall measurement (without perf, lightweight)
NUM_MEASUREMENT_RUNS = 3
# Number of warmup queries before each profiling window
WARMUP_QUERIES = 1000

# ── PG settings ─────────────────────────────────────────────────────────

PG_CONFIG = {
    "host":   "/tmp",
    "port":    5432,
    "user":   "postgres",
    "dbname": "vectordb",
}

PG_TUNE = {
    "shared_buffers":                   "32GB",
    "effective_cache_size":             "96GB",
    "work_mem":                         "1GB",
    "maintenance_work_mem":             "32GB",
    "max_worker_processes":             "32",
    "max_parallel_workers":             "32",
    "max_parallel_maintenance_workers": "28",
    "max_parallel_workers_per_gather":  "4",
    "effective_io_concurrency":         "200",
    "random_page_cost":                 "1.1",
    "wal_level":                        "minimal",
    "max_wal_senders":                  "0",
    "synchronous_commit":               "off",
    "full_page_writes":                 "off",
    "max_wal_size":                     "4GB",
    "wal_buffers":                      "64MB",
    "checkpoint_timeout":               "900",
    "huge_pages":                       "on",
    "jit":                              "off",
}

OUTPUT_DIR  = "results_perf_profile"
DATA_DIR    = "data"
TABLE_NAME  = "bench_cohere_medium_1m"
K           = 10
PGENV_DIR   = os.path.expanduser("~/.pgenv/pgsql")

DISTANCE_OPS = {
    "cosine": ("vector_cosine_ops", "<=>"),
    "l2":     ("vector_l2_ops",     "<->"),
}


# ═══════════════════════════════════════════════════════════════════════════════
#  Helpers
# ═══════════════════════════════════════════════════════════════════════════════

def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def connect():
    return psycopg2.connect(
        host=PG_CONFIG["host"],
        port=PG_CONFIG["port"],
        user=PG_CONFIG["user"],
        dbname=PG_CONFIG["dbname"],
    )


def pg_ctl(action):
    cmd = [
        os.path.join(PGENV_DIR, "bin", "pg_ctl"),
        "-D", os.path.join(PGENV_DIR, "data"),
        action,
    ]
    if action in ("start", "restart"):
        cmd.extend(["-o", f"-p {PG_CONFIG['port']}"])
        cmd.extend(["-l", os.path.join(PGENV_DIR, "data", "logfile")])
    log(f"pg_ctl {action}...")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        log(f"pg_ctl {action} stderr: {result.stderr.strip()}")
        raise RuntimeError(f"pg_ctl {action} failed (rc={result.returncode})")
    log(f"pg_ctl {action} OK")
    if action in ("start", "restart"):
        for _ in range(60):
            try:
                conn = connect()
                conn.close()
                return
            except Exception:
                time.sleep(1)
        raise RuntimeError("PG not available after restart")


def vec_to_str(v) -> str:
    return '[' + ','.join(f'{x:.8g}' for x in v) + ']'


def format_bytes(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def get_pg_backend_pid(conn) -> int:
    """Get the PID of the connected postgres backend process."""
    cur = conn.cursor()
    cur.execute("SELECT pg_backend_pid()")
    pid = cur.fetchone()[0]
    cur.close()
    return pid


def get_postmaster_pid() -> int:
    """Get the PID of the postgres postmaster (main) process."""
    result = subprocess.run(
        ["pgrep", "-x", "postgres"], capture_output=True, text=True)
    pids = result.stdout.strip().split('\n')
    if pids and pids[0]:
        return int(pids[0])
    raise RuntimeError("Cannot find postgres postmaster PID")


def run_cmd(cmd, check=True, timeout=300):
    """Run a shell command and return CompletedProcess."""
    log(f"  CMD: {' '.join(cmd[:6])}{'...' if len(cmd) > 6 else ''}")
    return subprocess.run(cmd, capture_output=True, text=True,
                          timeout=timeout, check=check)


# ═══════════════════════════════════════════════════════════════════════════════
#  Dataset Loading (reuses sweep_benchmark.py logic)
# ═══════════════════════════════════════════════════════════════════════════════

def download_dataset(data_dir, ds):
    """Download dataset from S3 if not present; return dict of local paths."""
    import pyarrow.parquet as pq

    ds_dir = os.path.join(data_dir, ds["s3_prefix"].replace("benchmark/", ""))
    os.makedirs(ds_dir, exist_ok=True)

    base_url = f"https://{ds['s3_bucket']}/{ds['s3_prefix']}"
    paths = {}

    # Train files
    train_paths = []
    for fname in ds["train_files"]:
        local = os.path.join(ds_dir, fname)
        if not os.path.exists(local):
            url = f"{base_url}/{fname}"
            log(f"  Downloading {url} ...")
            subprocess.run(["wget", "-q", "-O", local, url],
                           check=True, timeout=600)
        train_paths.append(local)
    paths["train"] = train_paths

    # Test file
    test_file = ds.get("test_file", "test.parquet")
    local_test = os.path.join(ds_dir, test_file)
    if not os.path.exists(local_test):
        url = f"{base_url}/{test_file}"
        log(f"  Downloading {url} ...")
        subprocess.run(["wget", "-q", "-O", local_test, url],
                       check=True, timeout=300)
    paths["test"] = local_test

    # Ground truth
    gt_file = ds.get("gt_file", "neighbors.parquet")
    local_gt = os.path.join(ds_dir, gt_file)
    if not os.path.exists(local_gt):
        url = f"{base_url}/{gt_file}"
        log(f"  Downloading {url} ...")
        subprocess.run(["wget", "-q", "-O", local_gt, url],
                       check=True, timeout=300)
    paths["gt"] = local_gt

    return paths


def load_test_and_gt(paths):
    """Load test vectors and ground truth neighbors."""
    import pyarrow.parquet as pq

    log("  Loading test vectors ...")
    tbl = pq.read_table(paths["test"])
    test_emb = np.array(tbl.column("emb").to_pylist(), dtype=np.float32)

    log("  Loading ground truth ...")
    tbl = pq.read_table(paths["gt"])
    if "neighbors_id" in tbl.column_names:
        gt = np.array(tbl.column("neighbors_id").to_pylist(), dtype=np.int64)
    else:
        gt = np.array(tbl.column("neighbors").to_pylist(), dtype=np.int64)

    log(f"  Test: {test_emb.shape}, GT: {gt.shape}")
    return test_emb, gt


def load_train_data(paths, ds):
    """Load training vectors (for data loading into PG)."""
    import pyarrow.parquet as pq

    all_ids = []
    all_vecs = []
    for path in paths["train"]:
        log(f"  Loading {path} ...")
        tbl = pq.read_table(path)
        if "id" in tbl.column_names:
            ids = np.array(tbl.column("id").to_pylist(), dtype=np.int64)
        else:
            ids = np.arange(len(tbl), dtype=np.int64)
        vecs = np.array(tbl.column("emb").to_pylist(), dtype=np.float32)
        all_ids.append(ids)
        all_vecs.append(vecs)

    ids = np.concatenate(all_ids)
    vecs = np.concatenate(all_vecs)
    log(f"  Loaded {ids.shape[0]:,} vectors ({vecs.shape[1]}-dim)")
    return ids, vecs


def load_data_to_pg(conn, ids, vecs, table_name, dim):
    """Create table and COPY data into PG."""
    from io import StringIO

    cur = conn.cursor()
    cur.execute(f"DROP TABLE IF EXISTS {table_name}")
    cur.execute(f"""
        CREATE TABLE {table_name} (
            id BIGINT PRIMARY KEY,
            embedding vector({dim})
        )
    """)
    conn.commit()

    log(f"  COPYing {len(ids):,} rows ...")
    batch_size = 50_000
    for start in range(0, len(ids), batch_size):
        end = min(start + batch_size, len(ids))
        buf = StringIO()
        for i in range(start, end):
            vec_str = vec_to_str(vecs[i])
            buf.write(f"{ids[i]}\t{vec_str}\n")
        buf.seek(0)
        cur.copy_from(buf, table_name, columns=("id", "embedding"))
        conn.commit()
        if (start // batch_size) % 4 == 0:
            log(f"    {end:,}/{len(ids):,} rows loaded")

    cur.execute(f"SELECT count(*) FROM {table_name}")
    n = cur.fetchone()[0]
    log(f"  Table {table_name}: {n:,} rows")
    cur.close()
    return n


# ═══════════════════════════════════════════════════════════════════════════════
#  Index Management
# ═══════════════════════════════════════════════════════════════════════════════

def drop_all_indexes(conn, table_name):
    """Drop all user-created indexes on the table."""
    cur = conn.cursor()
    cur.execute(f"""
        SELECT indexname FROM pg_indexes
        WHERE tablename = '{table_name}' AND indexname != '{table_name}_pkey'
    """)
    for row in cur.fetchall():
        log(f"  DROP INDEX {row[0]}")
        cur.execute(f"DROP INDEX IF EXISTS {row[0]}")
    conn.commit()
    cur.close()


def build_index(conn, idx_name, idx_cfg, table_name):
    """Build an index and return (build_time, index_size_bytes)."""
    itype = idx_cfg["index_type"]
    ops = idx_cfg["ops_class"]
    params = idx_cfg["build_params"]

    with_clause = ", ".join(f"{k} = {v}" for k, v in params.items())
    idx_full_name = f"idx_{idx_name}"

    # Drop if exists (may exist on another table with same name)
    cur = conn.cursor()
    cur.execute(f"DROP INDEX IF EXISTS {idx_full_name}")
    conn.commit()
    cur.close()

    sql = (f"CREATE INDEX {idx_full_name} ON {table_name} "
           f"USING {itype} (embedding {ops}) WITH ({with_clause})")

    log(f"  Building: {sql}")
    cur = conn.cursor()
    t0 = time.time()
    cur.execute(sql)
    conn.commit()
    build_time = time.time() - t0

    cur.execute(f"SELECT pg_relation_size('idx_{idx_name}')")
    idx_size = cur.fetchone()[0]
    cur.close()

    log(f"  Build time: {build_time:.1f}s, Size: {format_bytes(idx_size)}")
    return build_time, idx_size


def ensure_index_exists(conn, idx_name, table_name):
    """Check if index exists; return True if it does."""
    cur = conn.cursor()
    cur.execute(f"""
        SELECT count(*) FROM pg_indexes
        WHERE indexname = 'idx_{idx_name}' AND tablename = '{table_name}'
    """)
    exists = cur.fetchone()[0] > 0
    cur.close()
    return exists


# ═══════════════════════════════════════════════════════════════════════════════
#  PG Tuning
# ═══════════════════════════════════════════════════════════════════════════════

def setup_huge_pages():
    """Ensure huge pages are configured via sysctl."""
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("HugePages_Total:"):
                    current = int(line.split()[1])
                    if current >= 17000:
                        log(f"  Huge pages already configured: {current}")
                        return
        log("  Setting up huge pages (18000 × 2MB) ...")
        subprocess.run(["sudo", "sysctl", "-w", "vm.nr_hugepages=18000"],
                       check=True, capture_output=True)
    except Exception as e:
        log(f"  Warning: huge pages setup failed: {e}")


def tune_postgres():
    """Apply PG tuning via ALTER SYSTEM and restart."""
    setup_huge_pages()

    conn = connect()
    cur = conn.cursor()
    for param, value in PG_TUNE.items():
        cur.execute(f"ALTER SYSTEM SET {param} = %s", (value,))
        log(f"  SET {param} = {value}")
    conn.commit()
    cur.close()
    conn.close()

    pg_ctl("restart")
    log("PG tuning applied and restarted")


# ═══════════════════════════════════════════════════════════════════════════════
#  Query Runner (used during perf collection)
# ═══════════════════════════════════════════════════════════════════════════════

def run_queries_timed(conn, query_strs, ground_truth, search_param_name,
                      search_val, duration_s=None, max_queries=None):
    """
    Run queries on the connected backend. Returns dict with QPS, recall, latencies.

    If duration_s is set, run queries in a loop for that duration.
    If max_queries is set, run exactly that many queries.
    If neither, run len(query_strs) queries once.
    """
    _, dist_op = DISTANCE_OPS[DATASET["distance"]]
    sql = f"SELECT id FROM {TABLE_NAME} ORDER BY embedding {dist_op} %s::vector LIMIT %s"

    cur = conn.cursor()
    cur.execute(f"SET {search_param_name} = {search_val}")
    cur.execute("SET enable_seqscan = off")
    conn.commit()

    gt_k = min(K, ground_truth.shape[1])
    n_q = len(query_strs)
    latencies = []
    recall_hits = 0
    total_queries = 0

    t_start = time.time()
    q_idx = 0

    while True:
        # Check stop conditions
        if duration_s and (time.time() - t_start) >= duration_s:
            break
        if max_queries and total_queries >= max_queries:
            break
        if not duration_s and not max_queries and total_queries >= n_q:
            break

        i = q_idx % n_q
        t0 = time.perf_counter()
        cur.execute(sql, (query_strs[i], K))
        rows = cur.fetchall()
        t1 = time.perf_counter()

        latencies.append((t1 - t0) * 1000.0)
        result_ids = {r[0] for r in rows}
        gt_set = set(ground_truth[i, :gt_k].tolist())
        recall_hits += len(result_ids & gt_set)

        total_queries += 1
        q_idx += 1

    elapsed = time.time() - t_start
    qps = total_queries / elapsed if elapsed > 0 else 0
    recall = recall_hits / (total_queries * gt_k) if total_queries > 0 else 0

    lat = np.array(latencies) if latencies else np.array([0.0])
    return {
        "qps":           round(qps, 1),
        "recall":        round(recall, 6),
        "total_queries": total_queries,
        "elapsed_s":     round(elapsed, 2),
        "p50_ms":        round(float(np.percentile(lat, 50)), 3),
        "p95_ms":        round(float(np.percentile(lat, 95)), 3),
        "p99_ms":        round(float(np.percentile(lat, 99)), 3),
        "p999_ms":       round(float(np.percentile(lat, 99.9)), 3),
        "mean_ms":       round(float(np.mean(lat)), 3),
    }


def warmup(conn, query_strs, search_param_name, search_val, n=None):
    """Warm up the PG backend and buffer pool."""
    if n is None:
        n = WARMUP_QUERIES
    _, dist_op = DISTANCE_OPS[DATASET["distance"]]
    sql = f"SELECT id FROM {TABLE_NAME} ORDER BY embedding {dist_op} %s::vector LIMIT %s"

    cur = conn.cursor()
    cur.execute(f"SET {search_param_name} = {search_val}")
    cur.execute("SET enable_seqscan = off")
    conn.commit()

    for i in range(min(n, len(query_strs))):
        cur.execute(sql, (query_strs[i], K))
        cur.fetchall()
    cur.close()
    log(f"    Warmup: {min(n, len(query_strs))} queries")


def get_explain_buffers(conn, query_strs, search_param_name, search_val):
    """Run EXPLAIN (ANALYZE, BUFFERS) on a sample query; return plan text."""
    _, dist_op = DISTANCE_OPS[DATASET["distance"]]
    sql = f"SELECT id FROM {TABLE_NAME} ORDER BY embedding {dist_op} %s::vector LIMIT %s"

    cur = conn.cursor()
    cur.execute(f"SET {search_param_name} = {search_val}")
    cur.execute("SET enable_seqscan = off")
    conn.commit()

    cur.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) {sql}",
                (query_strs[0], K))
    plan = '\n'.join(row[0] for row in cur.fetchall())
    cur.close()
    return plan


# ═══════════════════════════════════════════════════════════════════════════════
#  Phase 1: perf stat
# ═══════════════════════════════════════════════════════════════════════════════

def run_perf_stat(pid, output_file, duration_s=PERF_STAT_DURATION):
    """
    Launch `perf stat` attached to a PID for duration_s seconds.
    Returns a subprocess.Popen object. The caller should wait() on it
    after the query load finishes or after duration_s.
    """
    events = ",".join(PERF_STAT_EVENTS)
    cmd = [
        "perf", "stat",
        "-e", events,
        "-p", str(pid),
        "-o", output_file,
        "--", "sleep", str(duration_s),
    ]
    log(f"    perf stat → {output_file} ({duration_s}s)")
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def parse_perf_stat(output_file):
    """Parse a perf stat output file into a dict of counter_name → value."""
    counters = {}
    try:
        with open(output_file) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or line.startswith('Performance'):
                    continue
                # Format: "1,234,567      cache-misses   # 12.34% of all cache refs"
                parts = line.split()
                if len(parts) >= 2:
                    val_str = parts[0].replace(',', '')
                    name = parts[1]
                    try:
                        val = int(val_str)
                        counters[name] = val
                    except ValueError:
                        try:
                            val = float(val_str)
                            counters[name] = val
                        except ValueError:
                            pass
    except FileNotFoundError:
        log(f"    WARNING: perf stat file not found: {output_file}")
    return counters


def phase1_perf_stat(query_strs, ground_truth, output_dir):
    """
    Phase 1: Run perf stat for all 9 config points (3 bands × 3 indexes).
    For each point:
      1. Set search param
      2. Warmup
      3. Launch perf stat attached to PG backend PID
      4. Run queries for perf_stat_duration seconds
      5. Collect perf stat results
      6. Measure QPS/recall (clean run without perf)
    """
    log("\n" + "=" * 70)
    log("  PHASE 1: perf stat — Hardware Counter Collection")
    log("=" * 70)

    all_results = {}

    for band_name, points in PROFILE_POINTS.items():
        log(f"\n{'─' * 60}")
        log(f"  Recall Band: {band_name}")
        log(f"{'─' * 60}")

        band_results = {}

        for idx_name, search_val, expected_recall in points:
            idx_cfg = INDEX_CONFIGS[idx_name]
            label = f"{idx_name}_sv{search_val}"
            log(f"\n  ▸ {idx_name} @ {idx_cfg['search_param_name']}={search_val} "
                f"(expected recall {expected_recall})")

            # ── Build or verify index ──
            conn = connect()
            conn.autocommit = True
            if not ensure_index_exists(conn, idx_name, TABLE_NAME):
                log(f"    Building index {idx_name} ...")
                drop_all_indexes(conn, TABLE_NAME)
                build_index(conn, idx_name, idx_cfg, TABLE_NAME)
            else:
                # Make sure this is the active index (drop others)
                cur = conn.cursor()
                cur.execute(f"""
                    SELECT indexname FROM pg_indexes
                    WHERE tablename = '{TABLE_NAME}'
                      AND indexname != '{TABLE_NAME}_pkey'
                      AND indexname != 'idx_{idx_name}'
                """)
                for row in cur.fetchall():
                    log(f"    Dropping other index: {row[0]}")
                    cur.execute(f"DROP INDEX IF EXISTS {row[0]}")
                conn.commit()
                cur.close()
            conn.close()

            # ── Fresh connection for profiling ──
            conn = connect()
            conn.autocommit = False
            pg_pid = get_pg_backend_pid(conn)
            log(f"    PG backend PID: {pg_pid}")

            # ── Warmup ──
            warmup(conn, query_strs, idx_cfg["search_param_name"], search_val)

            # ── EXPLAIN (ANALYZE, BUFFERS) ──
            explain_plan = get_explain_buffers(
                conn, query_strs, idx_cfg["search_param_name"], search_val)
            explain_file = os.path.join(output_dir, f"explain_{label}.txt")
            with open(explain_file, 'w') as f:
                f.write(explain_plan)
            log(f"    EXPLAIN saved → {explain_file}")

            # ── perf stat ──
            stat_file = os.path.join(output_dir, f"perf_stat_{label}.txt")
            perf_proc = run_perf_stat(pg_pid, stat_file, PERF_STAT_DURATION)

            # Run queries during the perf window
            query_result = run_queries_timed(
                conn, query_strs, ground_truth,
                idx_cfg["search_param_name"], search_val,
                duration_s=PERF_STAT_DURATION)

            perf_proc.wait(timeout=PERF_STAT_DURATION + 10)

            # Parse perf stat
            counters = parse_perf_stat(stat_file)

            # ── Clean measurement run (no perf overhead) ──
            log(f"    Clean measurement ({NUM_MEASUREMENT_RUNS} runs) ...")
            clean_runs = []
            for r in range(NUM_MEASUREMENT_RUNS):
                res = run_queries_timed(
                    conn, query_strs, ground_truth,
                    idx_cfg["search_param_name"], search_val)
                clean_runs.append(res)
                log(f"      run {r+1}: QPS={res['qps']:,.0f} R@{K}={res['recall']:.4f} "
                    f"P50={res['p50_ms']:.2f} P99={res['p99_ms']:.2f}ms")

            # Median of clean runs
            median_clean = {}
            for key in clean_runs[0]:
                if isinstance(clean_runs[0][key], (int, float)):
                    vals = [r[key] for r in clean_runs]
                    median_clean[key] = round(float(np.median(vals)), 6)

            conn.close()

            # ── Compute derived metrics ──
            derived = {}
            if counters.get("instructions") and counters.get("cycles"):
                derived["ipc"] = round(
                    counters["instructions"] / counters["cycles"], 3)
            if counters.get("cache-misses") and counters.get("cache-references"):
                derived["cache_miss_rate_%"] = round(
                    100 * counters["cache-misses"] / counters["cache-references"], 2)
            if counters.get("LLC-load-misses") and counters.get("LLC-loads"):
                derived["llc_miss_rate_%"] = round(
                    100 * counters["LLC-load-misses"] / counters["LLC-loads"], 2)
            if counters.get("dTLB-load-misses") and counters.get("dTLB-loads"):
                derived["dtlb_miss_rate_%"] = round(
                    100 * counters["dTLB-load-misses"] / counters["dTLB-loads"], 2)
            if counters.get("branch-misses") and counters.get("branches"):
                derived["branch_miss_rate_%"] = round(
                    100 * counters["branch-misses"] / counters["branches"], 2)
            if counters.get("L1-dcache-load-misses") and counters.get("L1-dcache-loads"):
                derived["l1d_miss_rate_%"] = round(
                    100 * counters["L1-dcache-load-misses"] / counters["L1-dcache-loads"], 2)
            # Per-query estimates
            n_queries_perf = query_result["total_queries"]
            if n_queries_perf > 0:
                for evt in ["cycles", "instructions", "cache-misses",
                            "LLC-load-misses", "dTLB-load-misses", "branch-misses",
                            "L1-dcache-load-misses"]:
                    if counters.get(evt):
                        derived[f"{evt}_per_query"] = round(
                            counters[evt] / n_queries_perf)

            band_results[idx_name] = {
                "search_param_value": search_val,
                "expected_recall":    expected_recall,
                "perf_stat_counters": counters,
                "derived_metrics":    derived,
                "perf_query_result":  query_result,
                "clean_measurement":  median_clean,
                "clean_runs":         clean_runs,
                "explain_plan_file":  explain_file,
            }

            # Print key metrics
            log(f"    ── Results ──")
            log(f"    QPS: {median_clean.get('qps', 0):,.0f}  "
                f"Recall: {median_clean.get('recall', 0):.4f}  "
                f"P50: {median_clean.get('p50_ms', 0):.2f}ms  "
                f"P99: {median_clean.get('p99_ms', 0):.2f}ms")
            log(f"    IPC: {derived.get('ipc', '?')}  "
                f"Cache miss: {derived.get('cache_miss_rate_%', '?')}%  "
                f"LLC miss: {derived.get('llc_miss_rate_%', '?')}%  "
                f"dTLB miss: {derived.get('dtlb_miss_rate_%', '?')}%  "
                f"Branch miss: {derived.get('branch_miss_rate_%', '?')}%")
            if derived.get("cycles_per_query"):
                log(f"    Per query: {derived.get('cycles_per_query', '?'):,} cycles  "
                    f"{derived.get('instructions_per_query', '?'):,} insns  "
                    f"{derived.get('cache-misses_per_query', '?'):,} cache-misses  "
                    f"{derived.get('LLC-load-misses_per_query', '?'):,} LLC-misses")

        all_results[band_name] = band_results

    return all_results


# ═══════════════════════════════════════════════════════════════════════════════
#  Phase 2: perf record + FlameGraph
# ═══════════════════════════════════════════════════════════════════════════════

def check_flamegraph_tools():
    """Check if FlameGraph tools are available; install if not."""
    fg_dir = os.path.expanduser("~/FlameGraph")
    if os.path.exists(os.path.join(fg_dir, "flamegraph.pl")):
        return fg_dir

    log("  Installing FlameGraph tools ...")
    subprocess.run(
        ["git", "clone", "https://github.com/brendangregg/FlameGraph.git", fg_dir],
        check=True, capture_output=True, timeout=60)
    return fg_dir


def run_perf_record(pid, output_file, duration_s=PERF_RECORD_DURATION, freq=PERF_RECORD_FREQ):
    """Launch perf record with call-graph sampling.

    Uses -e cpu-clock (software event) because Azure VMs do not expose
    hardware PMU counters (cycles, instructions, etc.) through the hypervisor.
    cpu-clock provides accurate on-CPU time profiling and produces useful
    flamegraphs without requiring PMU support.
    """
    cmd = [
        "perf", "record",
        "-e", "cpu-clock",         # software event (no PMU needed)
        "-g",                       # call graph (DWARF or frame pointer)
        "-F", str(freq),
        "-p", str(pid),
        "-o", output_file,
        "--", "sleep", str(duration_s),
    ]
    log(f"    perf record → {output_file} ({duration_s}s, {freq} Hz)")
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def generate_flamegraph(perf_data_file, svg_output, fg_dir):
    """Convert perf.data → flamegraph SVG using perf script + FlameGraph."""
    stackcollapse = os.path.join(fg_dir, "stackcollapse-perf.pl")
    flamegraph = os.path.join(fg_dir, "flamegraph.pl")

    log(f"    Generating flamegraph → {svg_output}")

    # perf script → stackcollapse → flamegraph
    cmd = (
        f"perf script -i {perf_data_file} | "
        f"perl {stackcollapse} | "
        f"perl {flamegraph} --title '{os.path.basename(svg_output).replace('.svg', '')}' "
        f"--width 1600 > {svg_output}"
    )
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=300)
    if result.returncode != 0:
        log(f"    WARNING: flamegraph generation failed: {result.stderr[:200]}")
        return False
    return True


def run_perf_annotate(perf_data_file, output_file, symbol=None):
    """Generate perf annotate output for top symbols."""
    cmd = ["perf", "annotate", "-i", perf_data_file, "--stdio"]
    if symbol:
        cmd.extend(["-s", symbol])
    log(f"    perf annotate → {output_file}")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        with open(output_file, 'w') as f:
            f.write(result.stdout[:500_000])  # Cap output size
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        log(f"    WARNING: perf annotate timed out (300s), skipping")
        with open(output_file, 'w') as f:
            f.write("# perf annotate timed out\n")
        return False


def get_perf_report_top(perf_data_file, n=30):
    """Get top N functions from perf report."""
    cmd = [
        "perf", "report",
        "-i", perf_data_file,
        "--stdio", "--no-children",
        "-n", "--percent-limit", "0.5",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    lines = result.stdout.strip().split('\n')
    # Extract function lines
    funcs = []
    for line in lines:
        line = line.strip()
        if line and line[0].isdigit() and '%' in line:
            funcs.append(line)
        if len(funcs) >= n:
            break
    return funcs


def phase2_perf_record(query_strs, ground_truth, output_dir):
    """
    Phase 2: Detailed perf record + FlameGraph for the ~0.992 recall band.
    """
    log("\n" + "=" * 70)
    log("  PHASE 2: perf record + FlameGraph — Deep Profiling")
    log(f"  Band: {PHASE2_BAND}")
    log("=" * 70)

    fg_dir = check_flamegraph_tools()
    points = PROFILE_POINTS[PHASE2_BAND]
    phase2_results = {}

    for idx_name, search_val, expected_recall in points:
        idx_cfg = INDEX_CONFIGS[idx_name]
        label = f"{idx_name}_sv{search_val}"
        log(f"\n  ▸ {idx_name} @ {idx_cfg['search_param_name']}={search_val}")

        # ── Ensure correct index ──
        conn = connect()
        conn.autocommit = True
        if not ensure_index_exists(conn, idx_name, TABLE_NAME):
            drop_all_indexes(conn, TABLE_NAME)
            build_index(conn, idx_name, idx_cfg, TABLE_NAME)
        else:
            cur = conn.cursor()
            cur.execute(f"""
                SELECT indexname FROM pg_indexes
                WHERE tablename = '{TABLE_NAME}'
                  AND indexname != '{TABLE_NAME}_pkey'
                  AND indexname != 'idx_{idx_name}'
            """)
            for row in cur.fetchall():
                cur.execute(f"DROP INDEX IF EXISTS {row[0]}")
            conn.commit()
            cur.close()
        conn.close()

        # ── Fresh connection ──
        conn = connect()
        conn.autocommit = False
        pg_pid = get_pg_backend_pid(conn)
        log(f"    PG backend PID: {pg_pid}")

        # ── Warmup ──
        warmup(conn, query_strs, idx_cfg["search_param_name"], search_val)

        # ── perf record (call graph) ──
        record_file = os.path.join(output_dir, f"perf_record_{label}.data")
        perf_proc = run_perf_record(pg_pid, record_file, PERF_RECORD_DURATION)

        # Run queries during perf recording
        query_result = run_queries_timed(
            conn, query_strs, ground_truth,
            idx_cfg["search_param_name"], search_val,
            duration_s=PERF_RECORD_DURATION)

        perf_proc.wait(timeout=PERF_RECORD_DURATION + 15)
        conn.close()

        # ── Generate FlameGraph ──
        svg_file = os.path.join(output_dir, f"flamegraph_{label}.svg")
        generate_flamegraph(record_file, svg_file, fg_dir)

        # ── perf report (top functions) ──
        top_funcs = get_perf_report_top(record_file)
        report_file = os.path.join(output_dir, f"perf_report_{label}.txt")
        with open(report_file, 'w') as f:
            f.write(f"Top functions for {label}\n")
            f.write(f"{'=' * 70}\n\n")
            for line in top_funcs:
                f.write(line + '\n')

        # ── perf annotate (top 3 hotspots) ──
        # Extract function names from top_funcs for annotation
        annotate_file = os.path.join(output_dir, f"perf_annotate_{label}.txt")
        run_perf_annotate(record_file, annotate_file)

        log(f"    Top functions:")
        for line in top_funcs[:10]:
            log(f"      {line}")

        phase2_results[idx_name] = {
            "search_param_value": search_val,
            "flamegraph_svg":     svg_file,
            "perf_report_file":   report_file,
            "perf_data_file":     record_file,
            "top_functions":      top_funcs,
            "query_result":       query_result,
        }

    return phase2_results


# ═══════════════════════════════════════════════════════════════════════════════
#  Report Generation
# ═══════════════════════════════════════════════════════════════════════════════

def generate_report(phase1_results, phase2_results, output_dir):
    """Generate a markdown summary report."""
    report_path = os.path.join(output_dir, "profiling_report.md")
    log(f"\nGenerating report → {report_path}")

    lines = []
    lines.append("# DiskANN Profiling Report — Round 3 Rerun")
    lines.append(f"\nGenerated: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"\nDataset: {DATASET['name']} ({DATASET['dim']}-dim, {DATASET['distance']})")
    lines.append("")

    # ── Phase 1 Summary Table ──
    if phase1_results:
        lines.append("## Phase 1: Hardware Counter Comparison")
        lines.append("")

        for band_name, band_data in phase1_results.items():
            lines.append(f"### {band_name}")
            lines.append("")

            # QPS / Recall table
            lines.append("| Index | Search Param | QPS | Recall@10 | P50 ms | P99 ms |")
            lines.append("|-------|-------------|-----|-----------|--------|--------|")
            for idx_name, data in band_data.items():
                m = data["clean_measurement"]
                sv = data["search_param_value"]
                param_name = INDEX_CONFIGS[idx_name]["search_param_name"].split(".")[-1]
                lines.append(
                    f"| {idx_name} | {param_name}={sv} | "
                    f"{m.get('qps', 0):,.0f} | {m.get('recall', 0):.4f} | "
                    f"{m.get('p50_ms', 0):.2f} | {m.get('p99_ms', 0):.2f} |")
            lines.append("")

            # Hardware counters table
            lines.append("| Metric | " + " | ".join(band_data.keys()) + " |")
            lines.append("|--------|" + "|".join(["--------"] * len(band_data)) + "|")

            derived_keys = [
                ("IPC", "ipc"),
                ("Cache miss %", "cache_miss_rate_%"),
                ("L1d miss %", "l1d_miss_rate_%"),
                ("LLC miss %", "llc_miss_rate_%"),
                ("dTLB miss %", "dtlb_miss_rate_%"),
                ("Branch miss %", "branch_miss_rate_%"),
                ("Cycles/query", "cycles_per_query"),
                ("Insns/query", "instructions_per_query"),
                ("Cache-misses/query", "cache-misses_per_query"),
                ("LLC-misses/query", "LLC-load-misses_per_query"),
                ("dTLB-misses/query", "dTLB-load-misses_per_query"),
            ]

            for label, key in derived_keys:
                vals = []
                for idx_name, data in band_data.items():
                    v = data["derived_metrics"].get(key, "—")
                    if isinstance(v, (int, float)):
                        if "per_query" in key:
                            vals.append(f"{v:,.0f}")
                        else:
                            vals.append(f"{v}")
                    else:
                        vals.append(str(v))
                lines.append(f"| {label} | " + " | ".join(vals) + " |")
            lines.append("")

    # ── Phase 2 Summary ──
    if phase2_results:
        lines.append("## Phase 2: Function-Level Profiling (FlameGraph)")
        lines.append(f"\nBand: {PHASE2_BAND}")
        lines.append("")

        for idx_name, data in phase2_results.items():
            sv = data["search_param_value"]
            lines.append(f"### {idx_name} (search_param={sv})")
            lines.append("")
            lines.append(f"FlameGraph: [{os.path.basename(data['flamegraph_svg'])}]"
                         f"({os.path.basename(data['flamegraph_svg'])})")
            lines.append("")
            lines.append("**Top Functions:**")
            lines.append("```")
            for func_line in data.get("top_functions", [])[:15]:
                lines.append(func_line)
            lines.append("```")
            lines.append("")

    # ── EXPLAIN plans ──
    lines.append("## EXPLAIN (ANALYZE, BUFFERS) Plans")
    lines.append("")
    if phase1_results:
        for band_name, band_data in phase1_results.items():
            for idx_name, data in band_data.items():
                ef = data.get("explain_plan_file", "")
                if ef and os.path.exists(ef):
                    lines.append(f"### {idx_name} @ {band_name}")
                    lines.append("```")
                    with open(ef) as f:
                        lines.append(f.read().strip())
                    lines.append("```")
                    lines.append("")

    with open(report_path, 'w') as f:
        f.write('\n'.join(lines))

    log(f"Report: {report_path}")
    return report_path


# ═══════════════════════════════════════════════════════════════════════════════
#  Main
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    ap = argparse.ArgumentParser(
        description="DiskANN Profiling Benchmark with Linux perf")
    ap.add_argument("--phase",      type=int, choices=[1, 2], default=None,
                    help="Run only Phase 1 or 2 (default: both)")
    ap.add_argument("--skip-tune",  action="store_true",
                    help="Skip PG tuning")
    ap.add_argument("--skip-load",  action="store_true",
                    help="Skip data loading (reuse existing table)")
    ap.add_argument("--skip-build", action="store_true",
                    help="Skip index builds (reuse existing indexes)")
    ap.add_argument("--output-dir", default=OUTPUT_DIR)
    args = ap.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)

    log("=" * 70)
    log("  DiskANN Profiling Benchmark")
    log(f"  Dataset: {DATASET['name']} ({DATASET['dim']}-dim)")
    log(f"  Output:  {args.output_dir}")
    log(f"  Phase:   {args.phase or 'both (1 + 2)'}")
    log("=" * 70)

    # ── Check perf availability ──
    try:
        result = subprocess.run(["perf", "version"],
                                capture_output=True, text=True, timeout=5)
        log(f"  perf: {result.stdout.strip()}")
    except (FileNotFoundError, subprocess.TimeoutExpired):
        log("ERROR: 'perf' not found. Install with: sudo apt install linux-tools-common linux-tools-$(uname -r)")
        sys.exit(1)

    # ── PG tuning ──
    if not args.skip_tune:
        tune_postgres()
    else:
        log("Skipping PG tuning")

    # ── Download + load data ──
    log("\nDownloading dataset ...")
    paths = download_dataset(DATA_DIR, DATASET)

    test_vecs, gt_neighbors = load_test_and_gt(paths)
    ground_truth = gt_neighbors[:, :K]

    if not args.skip_load:
        log("\nLoading data into PG ...")
        ids, vecs = load_train_data(paths, DATASET)
        conn = connect()
        load_data_to_pg(conn, ids, vecs, TABLE_NAME, DATASET["dim"])
        conn.close()
        del ids, vecs
    else:
        log("Skipping data load (--skip-load)")
        conn = connect()
        cur = conn.cursor()
        cur.execute(f"SELECT count(*) FROM {TABLE_NAME}")
        n = cur.fetchone()[0]
        cur.close()
        conn.close()
        log(f"Existing table: {n:,} rows")

    # Pre-compute query strings
    log("Pre-formatting query vectors ...")
    query_strs = [vec_to_str(q) for q in test_vecs]
    log(f"  {len(query_strs):,} queries")
    del test_vecs

    # ── Build all needed indexes (sequentially; each will be dropped/rebuilt as needed) ──
    if not args.skip_build:
        log("\nPre-building all indexes ...")
        build_info = {}
        conn = connect()
        conn.autocommit = True
        for idx_name, idx_cfg in INDEX_CONFIGS.items():
            drop_all_indexes(conn, TABLE_NAME)
            bt, bs = build_index(conn, idx_name, idx_cfg, TABLE_NAME)
            build_info[idx_name] = {"build_time_s": bt, "index_size_bytes": bs}
        conn.close()

        # Save build info
        with open(os.path.join(args.output_dir, "build_info.json"), 'w') as f:
            json.dump(build_info, f, indent=2)
    else:
        log("Skipping index builds")

    # ── Phase 1 ──
    phase1_results = None
    if args.phase is None or args.phase == 1:
        phase1_results = phase1_perf_stat(query_strs, ground_truth, args.output_dir)

        # Save Phase 1 results
        p1_path = os.path.join(args.output_dir, "phase1_results.json")
        with open(p1_path, 'w') as f:
            json.dump(phase1_results, f, indent=2, default=str)
        log(f"\nPhase 1 results saved → {p1_path}")

    # ── Phase 2 ──
    phase2_results = None
    if args.phase is None or args.phase == 2:
        phase2_results = phase2_perf_record(query_strs, ground_truth, args.output_dir)

        # Save Phase 2 results
        p2_path = os.path.join(args.output_dir, "phase2_results.json")
        with open(p2_path, 'w') as f:
            json.dump(phase2_results, f, indent=2, default=str)
        log(f"\nPhase 2 results saved → {p2_path}")

    # ── Report ──
    # Load saved results if running single phase
    if phase1_results is None:
        p1_path = os.path.join(args.output_dir, "phase1_results.json")
        if os.path.exists(p1_path):
            with open(p1_path) as f:
                phase1_results = json.load(f)

    generate_report(phase1_results, phase2_results, args.output_dir)

    log("\n" + "=" * 70)
    log("  PROFILING BENCHMARK COMPLETE")
    log("=" * 70)
    log(f"  Output directory: {args.output_dir}/")
    log(f"  Files:")
    for f in sorted(os.listdir(args.output_dir)):
        fp = os.path.join(args.output_dir, f)
        if os.path.isfile(fp):
            sz = os.path.getsize(fp)
            log(f"    {f:50s} {format_bytes(sz)}")


if __name__ == "__main__":
    main()
