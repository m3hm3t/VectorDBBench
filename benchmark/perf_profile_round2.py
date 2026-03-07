#!/usr/bin/env python3
"""
DiskANN Profiling Round 2 — Page Faults, Buffer Distribution, Differential Flamegraphs

Investigates the smoking-gun signals from Round 1:
  1. Page faults (88,809 for DA-r64 L=200 vs 9 for HNSW ef=200)
  2. Per-query buffer hit distribution (1000 queries, EXPLAIN BUFFERS)
  3. Differential flamegraphs (HNSW vs DiskANN via difffolded.pl)
  4. Page fault call stacks (perf record -e page-faults -g)
  5. PG wait event sampling (pg_stat_activity polling during queries)

Focuses on two recall bands:
  - ~0.992 (production operating point) for differential flamegraph
  - ~0.997 (high recall) for page fault investigation

Usage:
  python3 perf_profile_round2.py                        # Full run
  python3 perf_profile_round2.py --skip-load            # Reuse existing table
  python3 perf_profile_round2.py --skip-tune            # Skip PG tuning
  python3 perf_profile_round2.py --skip-build           # Skip index builds
  python3 perf_profile_round2.py --phase 1              # Buffer distribution only
  python3 perf_profile_round2.py --phase 2              # Page fault profiling only
  python3 perf_profile_round2.py --phase 3              # Differential flamegraph only
  python3 perf_profile_round2.py --phase 4              # Wait event sampling only
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any, Optional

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

# ── Round 2 investigation points ────────────────────────────────────────

# Phase 1 (buffer distribution) + Phase 4 (wait events): all configs
# Phase 2 (page faults): focus on high-recall ~0.997
# Phase 3 (differential flamegraph): ~0.992 band

INVESTIGATION_POINTS = {
    # Production recall band (~0.992) — for differential flamegraph
    "band_0.992": [
        ("hnsw_m32",    100),
        ("diskann_r32", 150),
        ("diskann_r64", 75),
    ],
    # High recall band (~0.997) — for page fault deep-dive
    "band_0.997": [
        ("hnsw_m32",    200),
        ("diskann_r32", 400),
        ("diskann_r64", 200),
    ],
}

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

# ── perf settings ───────────────────────────────────────────────────────

PERF_RECORD_FREQ = 999
PERF_RECORD_DURATION = 20      # seconds for cpu-clock profiling
PAGE_FAULT_DURATION = 30       # seconds for page-fault profiling (longer to capture enough events)

# ── Query settings ──────────────────────────────────────────────────────

NUM_BUFFER_QUERIES = 1000      # queries for buffer distribution analysis
WARMUP_QUERIES = 200           # warmup before each phase
WAIT_EVENT_POLL_INTERVAL = 0.005  # 5ms polling for pg_stat_activity
WAIT_EVENT_QUERY_BATCHES = 5   # number of batches for wait event sampling
WAIT_EVENT_BATCH_SIZE = 200    # queries per batch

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

OUTPUT_DIR  = "results_perf_round2"
DATA_DIR    = "data"
TABLE_NAME  = "bench_cohere_medium_1m"
K           = 10
PGENV_DIR   = os.path.expanduser("~/.pgenv/pgsql")
FLAMEGRAPH_DIR = os.path.expanduser("~/FlameGraph")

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
    pgctl = os.path.join(PGENV_DIR, "bin", "pg_ctl")
    data_dir = os.path.join(PGENV_DIR, "data")
    cmd = [pgctl, action, "-D", data_dir]
    if action == "start":
        cmd += ["-l", os.path.join(PGENV_DIR, "data", "server.log")]
    elif action == "stop":
        cmd += ["-m", "fast"]
    subprocess.run(cmd, check=True, capture_output=True)
    if action == "start":
        time.sleep(2)


def ensure_extensions(conn):
    with conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        cur.execute("CREATE EXTENSION IF NOT EXISTS pg_diskann;")
    conn.commit()


def find_pg_pid():
    """Find the postgres backend PID for our connection."""
    conn = connect()
    with conn.cursor() as cur:
        cur.execute("SELECT pg_backend_pid();")
        pid = cur.fetchone()[0]
    conn.close()
    return pid


def get_all_pg_pids():
    """Get all postgres backend PIDs."""
    try:
        result = subprocess.run(
            ["pgrep", "-x", "postgres"],
            capture_output=True, text=True, check=True
        )
        return [int(pid) for pid in result.stdout.strip().split('\n') if pid]
    except subprocess.CalledProcessError:
        return []


# ═══════════════════════════════════════════════════════════════════════════════
#  Data Loading (reuse from round 1)
# ═══════════════════════════════════════════════════════════════════════════════

def download_s3(s3_path, local_path):
    if os.path.exists(local_path):
        log(f"  Already have {local_path}")
        return
    os.makedirs(os.path.dirname(local_path), exist_ok=True)
    url = f"https://{DATASET['s3_bucket']}/{DATASET['s3_prefix']}/{s3_path}"
    log(f"  Downloading {url} → {local_path}")
    subprocess.run(["wget", "-q", "-O", local_path, url], check=True)


def load_dataset():
    import pyarrow.parquet as pq

    data_dir = DATA_DIR
    os.makedirs(data_dir, exist_ok=True)

    # Download files
    for f in DATASET["train_files"]:
        download_s3(f, os.path.join(data_dir, f))
    download_s3(DATASET["test_file"], os.path.join(data_dir, DATASET["test_file"]))
    download_s3(DATASET["gt_file"], os.path.join(data_dir, DATASET["gt_file"]))

    # Load test queries + ground truth
    test_table = pq.read_table(os.path.join(data_dir, DATASET["test_file"]))
    queries = np.array(test_table["emb"].to_pylist(), dtype=np.float32)

    gt_table = pq.read_table(os.path.join(data_dir, DATASET["gt_file"]))
    gt_neighbors = np.array(gt_table["neighbors_id"].to_pylist(), dtype=np.int64)

    return queries, gt_neighbors


def check_table_exists():
    conn = connect()
    with conn.cursor() as cur:
        cur.execute(f"SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = '{TABLE_NAME}');")
        exists = cur.fetchone()[0]
    conn.close()
    return exists


def load_table_if_needed():
    if check_table_exists():
        log(f"Table {TABLE_NAME} already exists, using it")
        return
    log(f"Table {TABLE_NAME} not found — loading data")
    load_data_to_pg()


def load_data_to_pg():
    import pyarrow.parquet as pq

    data_dir = DATA_DIR
    conn = connect()
    ensure_extensions(conn)

    dim = DATASET["dim"]
    with conn.cursor() as cur:
        cur.execute(f"DROP TABLE IF EXISTS {TABLE_NAME};")
        cur.execute(f"""
            CREATE TABLE {TABLE_NAME} (
                id   BIGINT PRIMARY KEY,
                embedding vector({dim})
            );
        """)
    conn.commit()

    row_id = 0
    for f in DATASET["train_files"]:
        path = os.path.join(data_dir, f)
        log(f"  Loading {path}...")
        table = pq.read_table(path)
        embeddings = table["emb"].to_pylist()
        batch_size = 5000
        for i in range(0, len(embeddings), batch_size):
            batch = embeddings[i:i+batch_size]
            values = []
            for emb in batch:
                vec_str = "[" + ",".join(str(x) for x in emb) + "]"
                values.append(f"({row_id}, '{vec_str}')")
                row_id += 1
            with conn.cursor() as cur:
                cur.execute(f"INSERT INTO {TABLE_NAME} (id, embedding) VALUES " + ",".join(values) + ";")
            conn.commit()
            if (i // batch_size) % 20 == 0:
                log(f"    Inserted {row_id:,} rows...")

    log(f"  Loaded {row_id:,} rows total")
    conn.close()


# ═══════════════════════════════════════════════════════════════════════════════
#  PG Tuning
# ═══════════════════════════════════════════════════════════════════════════════

def tune_postgresql():
    log("Tuning PostgreSQL...")
    conf_path = os.path.join(PGENV_DIR, "data", "postgresql.conf")
    with open(conf_path, "a") as f:
        f.write("\n# === Round 2 Profiling Tuning ===\n")
        for k, v in PG_TUNE.items():
            f.write(f"{k} = '{v}'\n")

    pg_ctl("stop")
    time.sleep(2)
    pg_ctl("start")
    log("  PostgreSQL restarted with tuning")


# ═══════════════════════════════════════════════════════════════════════════════
#  Index Building (reuse existing indexes if possible)
# ═══════════════════════════════════════════════════════════════════════════════

def check_index_exists(conn, index_name):
    with conn.cursor() as cur:
        cur.execute(f"SELECT EXISTS (SELECT FROM pg_indexes WHERE indexname = '{index_name}');")
        return cur.fetchone()[0]


def build_indexes(skip_build=False):
    conn = connect()
    ensure_extensions(conn)
    ops_class, dist_op = DISTANCE_OPS[DATASET["distance"]]

    for idx_name, cfg in INDEX_CONFIGS.items():
        full_idx_name = f"idx_{idx_name}"
        if skip_build and check_index_exists(conn, full_idx_name):
            log(f"  Index {full_idx_name} already exists, skipping build")
            continue

        log(f"Building index {full_idx_name}...")
        with conn.cursor() as cur:
            cur.execute(f"DROP INDEX IF EXISTS {full_idx_name};")
            conn.commit()

            if cfg["index_type"] == "hnsw":
                bp = cfg["build_params"]
                sql = f"""
                    CREATE INDEX {full_idx_name} ON {TABLE_NAME}
                    USING hnsw (embedding {ops_class})
                    WITH (m = {bp['m']}, ef_construction = {bp['ef_construction']});
                """
            elif cfg["index_type"] == "diskann":
                bp = cfg["build_params"]
                sql = f"""
                    CREATE INDEX {full_idx_name} ON {TABLE_NAME}
                    USING diskann (embedding {ops_class})
                    WITH (max_neighbors = {bp['max_neighbors']}, l_value_ib = {bp['l_value_ib']});
                """

            t0 = time.time()
            cur.execute(sql)
            conn.commit()
            elapsed = time.time() - t0
            log(f"  {full_idx_name} built in {elapsed:.1f}s")

    conn.close()


# ═══════════════════════════════════════════════════════════════════════════════
#  Phase 1: Per-Query Buffer Distribution (EXPLAIN BUFFERS)
# ═══════════════════════════════════════════════════════════════════════════════

def run_phase1_buffer_distribution(queries, gt_neighbors, output_dir):
    """Run EXPLAIN (ANALYZE, BUFFERS) for every query on each config."""
    log("=" * 72)
    log("PHASE 1: Per-Query Buffer Distribution (EXPLAIN BUFFERS)")
    log("=" * 72)

    ops_class, dist_op = DISTANCE_OPS[DATASET["distance"]]
    results = {}

    for band_name, points in INVESTIGATION_POINTS.items():
        for idx_name, search_param in points:
            cfg = INDEX_CONFIGS[idx_name]
            label = f"{idx_name}_sv{search_param}"
            log(f"\n--- {label} ({band_name}) ---")

            conn = connect()

            # Set search parameter
            with conn.cursor() as cur:
                cur.execute(f"SET {cfg['search_param_name']} = {search_param};")
            conn.commit()

            # Warmup
            log(f"  Warming up ({WARMUP_QUERIES} queries)...")
            with conn.cursor() as cur:
                for i in range(min(WARMUP_QUERIES, len(queries))):
                    vec_str = "[" + ",".join(str(x) for x in queries[i]) + "]"
                    cur.execute(f"""
                        SELECT id FROM {TABLE_NAME}
                        ORDER BY embedding {dist_op} '{vec_str}'::vector
                        LIMIT {K};
                    """)
                    cur.fetchall()

            # Run EXPLAIN BUFFERS for each query
            log(f"  Running EXPLAIN BUFFERS for {NUM_BUFFER_QUERIES} queries...")
            buffer_data = []
            correct_total = 0
            n_queries = min(NUM_BUFFER_QUERIES, len(queries))

            for i in range(n_queries):
                vec_str = "[" + ",".join(str(x) for x in queries[i]) + "]"

                with conn.cursor() as cur:
                    cur.execute(f"""
                        EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
                        SELECT id FROM {TABLE_NAME}
                        ORDER BY embedding {dist_op} '{vec_str}'::vector
                        LIMIT {K};
                    """)
                    explain_json = cur.fetchone()[0]

                    plan = explain_json[0]["Plan"]
                    exec_time = explain_json[0]["Execution Time"]

                    # Extract buffer info
                    shared_hit = plan.get("Shared Hit Blocks", 0)
                    shared_read = plan.get("Shared Read Blocks", 0)
                    shared_written = plan.get("Shared Written Blocks", 0)
                    local_hit = plan.get("Local Hit Blocks", 0)
                    local_read = plan.get("Local Read Blocks", 0)
                    temp_read = plan.get("Temp Read Blocks", 0)
                    temp_written = plan.get("Temp Written Blocks", 0)

                    # Also get IDs for recall calculation
                    # We need a separate query for actual IDs since EXPLAIN doesn't return rows
                    cur.execute(f"""
                        SELECT id FROM {TABLE_NAME}
                        ORDER BY embedding {dist_op} '{vec_str}'::vector
                        LIMIT {K};
                    """)
                    result_ids = set(row[0] for row in cur.fetchall())

                # Calculate recall for this query
                gt = set(gt_neighbors[i][:K].tolist())
                correct = len(result_ids.intersection(gt))
                correct_total += correct

                buffer_data.append({
                    "query_idx": i,
                    "shared_hit": shared_hit,
                    "shared_read": shared_read,
                    "shared_written": shared_written,
                    "local_hit": local_hit,
                    "local_read": local_read,
                    "temp_read": temp_read,
                    "temp_written": temp_written,
                    "exec_time_ms": exec_time,
                    "recall": correct / K,
                })

                if (i + 1) % 200 == 0:
                    log(f"    {i+1}/{n_queries} queries done...")

            overall_recall = correct_total / (n_queries * K)

            # Compute statistics
            shared_hits = [d["shared_hit"] for d in buffer_data]
            shared_reads = [d["shared_read"] for d in buffer_data]
            exec_times = [d["exec_time_ms"] for d in buffer_data]
            per_query_recall = [d["recall"] for d in buffer_data]

            stats = {
                "label": label,
                "band": band_name,
                "index": idx_name,
                "search_param": search_param,
                "num_queries": n_queries,
                "overall_recall": overall_recall,
                "shared_hit": {
                    "min": int(np.min(shared_hits)),
                    "max": int(np.max(shared_hits)),
                    "mean": float(np.mean(shared_hits)),
                    "median": float(np.median(shared_hits)),
                    "p5": float(np.percentile(shared_hits, 5)),
                    "p25": float(np.percentile(shared_hits, 25)),
                    "p75": float(np.percentile(shared_hits, 75)),
                    "p95": float(np.percentile(shared_hits, 95)),
                    "p99": float(np.percentile(shared_hits, 99)),
                    "std": float(np.std(shared_hits)),
                },
                "shared_read": {
                    "min": int(np.min(shared_reads)),
                    "max": int(np.max(shared_reads)),
                    "mean": float(np.mean(shared_reads)),
                    "total": int(np.sum(shared_reads)),
                },
                "exec_time_ms": {
                    "min": float(np.min(exec_times)),
                    "max": float(np.max(exec_times)),
                    "mean": float(np.mean(exec_times)),
                    "median": float(np.median(exec_times)),
                    "p95": float(np.percentile(exec_times, 95)),
                    "p99": float(np.percentile(exec_times, 99)),
                    "std": float(np.std(exec_times)),
                },
                "recall_distribution": {
                    "mean": float(np.mean(per_query_recall)),
                    "min": float(np.min(per_query_recall)),
                    "p5": float(np.percentile(per_query_recall, 5)),
                    "p25": float(np.percentile(per_query_recall, 25)),
                    "median": float(np.median(per_query_recall)),
                },
            }

            results[label] = stats
            log(f"  Recall: {overall_recall:.4f}")
            log(f"  Buffer hits — mean: {stats['shared_hit']['mean']:.0f}, "
                f"median: {stats['shared_hit']['median']:.0f}, "
                f"p5: {stats['shared_hit']['p5']:.0f}, "
                f"p95: {stats['shared_hit']['p95']:.0f}, "
                f"min: {stats['shared_hit']['min']}, "
                f"max: {stats['shared_hit']['max']}")
            log(f"  Exec time — mean: {stats['exec_time_ms']['mean']:.2f}ms, "
                f"p95: {stats['exec_time_ms']['p95']:.2f}ms, "
                f"p99: {stats['exec_time_ms']['p99']:.2f}ms")

            # Save per-query data
            pq_file = os.path.join(output_dir, f"buffer_per_query_{label}.json")
            with open(pq_file, "w") as f:
                json.dump(buffer_data, f, indent=2)

            conn.close()

    # Save summary
    summary_file = os.path.join(output_dir, "phase1_buffer_distribution.json")
    with open(summary_file, "w") as f:
        json.dump(results, f, indent=2)
    log(f"\nPhase 1 results saved to {summary_file}")
    return results


# ═══════════════════════════════════════════════════════════════════════════════
#  Phase 2: Page Fault Call Stacks (perf record -e page-faults)
# ═══════════════════════════════════════════════════════════════════════════════

def run_phase2_page_fault_profiling(queries, output_dir):
    """Use perf record -e page-faults to capture page fault call stacks."""
    log("=" * 72)
    log("PHASE 2: Page Fault Call Stacks (perf record -e page-faults)")
    log("=" * 72)

    ops_class, dist_op = DISTANCE_OPS[DATASET["distance"]]
    results = {}

    # Focus on high-recall band where page faults are most extreme
    band = "band_0.997"
    points = INVESTIGATION_POINTS[band]

    for idx_name, search_param in points:
        cfg = INDEX_CONFIGS[idx_name]
        label = f"{idx_name}_sv{search_param}"
        log(f"\n--- Page Fault Profiling: {label} ({band}) ---")

        # Step 1: Start a query connection and get its PID
        conn = connect()
        with conn.cursor() as cur:
            cur.execute("SELECT pg_backend_pid();")
            backend_pid = cur.fetchone()[0]
        log(f"  Backend PID: {backend_pid}")

        # Set search parameter
        with conn.cursor() as cur:
            cur.execute(f"SET {cfg['search_param_name']} = {search_param};")
        conn.commit()

        # Warmup
        log(f"  Warming up...")
        with conn.cursor() as cur:
            for i in range(WARMUP_QUERIES):
                vec_str = "[" + ",".join(str(x) for x in queries[i]) + "]"
                cur.execute(f"""
                    SELECT id FROM {TABLE_NAME}
                    ORDER BY embedding {dist_op} '{vec_str}'::vector
                    LIMIT {K};
                """)
                cur.fetchall()

        # Step 2: Start perf record -e page-faults
        perf_data_file = os.path.join(output_dir, f"perf_pagefault_{label}.data")
        perf_cmd = [
            "perf", "record",
            "-e", "page-faults",
            "-g",                    # call-graph (dwarf or fp)
            "--call-graph", "fp",    # frame pointers (lighter weight)
            "-p", str(backend_pid),
            "-o", perf_data_file,
        ]
        log(f"  Starting perf record: {' '.join(perf_cmd)}")
        perf_proc = subprocess.Popen(perf_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(1)  # let perf attach

        # Step 3: Run queries for the profiling duration
        log(f"  Running queries for {PAGE_FAULT_DURATION}s under perf...")
        query_count = 0
        t_start = time.time()
        with conn.cursor() as cur:
            while time.time() - t_start < PAGE_FAULT_DURATION:
                qi = query_count % len(queries)
                vec_str = "[" + ",".join(str(x) for x in queries[qi]) + "]"
                cur.execute(f"""
                    SELECT id FROM {TABLE_NAME}
                    ORDER BY embedding {dist_op} '{vec_str}'::vector
                    LIMIT {K};
                """)
                cur.fetchall()
                query_count += 1
        elapsed = time.time() - t_start
        qps = query_count / elapsed

        # Step 4: Stop perf
        log(f"  Stopping perf after {query_count} queries ({qps:.1f} QPS)...")
        perf_proc.send_signal(signal.SIGINT)
        try:
            perf_proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            perf_proc.kill()
            perf_proc.wait()

        # Step 5: Generate perf report
        report_file = os.path.join(output_dir, f"perf_pagefault_report_{label}.txt")
        try:
            result = subprocess.run(
                ["perf", "report", "-i", perf_data_file, "--stdio", "--sort", "comm,dso,symbol",
                 "-n", "--no-children"],
                capture_output=True, text=True, timeout=120
            )
            with open(report_file, "w") as f:
                f.write(result.stdout)
            log(f"  Page fault report saved to {report_file}")
        except Exception as e:
            log(f"  WARNING: perf report failed: {e}")

        # Step 6: Generate page-fault flamegraph
        fg_file = os.path.join(output_dir, f"flamegraph_pagefault_{label}.svg")
        folded_file = os.path.join(output_dir, f"pagefault_folded_{label}.txt")
        try:
            stackcollapse = os.path.join(FLAMEGRAPH_DIR, "stackcollapse-perf.pl")
            flamegraph = os.path.join(FLAMEGRAPH_DIR, "flamegraph.pl")

            # perf script -> stackcollapse -> flamegraph
            perf_script = subprocess.run(
                ["perf", "script", "-i", perf_data_file],
                capture_output=True, text=True, timeout=120
            )
            collapse = subprocess.run(
                ["perl", stackcollapse],
                input=perf_script.stdout,
                capture_output=True, text=True, timeout=60
            )

            # Save folded stacks for later differential analysis
            with open(folded_file, "w") as f:
                f.write(collapse.stdout)

            fg_result = subprocess.run(
                ["perl", flamegraph,
                 "--title", f"Page Faults: {label}",
                 "--countname", "faults"],
                input=collapse.stdout,
                capture_output=True, text=True, timeout=60
            )
            with open(fg_file, "w") as f:
                f.write(fg_result.stdout)
            log(f"  Page fault flamegraph saved to {fg_file}")
        except Exception as e:
            log(f"  WARNING: flamegraph generation failed: {e}")

        results[label] = {
            "index": idx_name,
            "search_param": search_param,
            "band": band,
            "query_count": query_count,
            "elapsed_s": elapsed,
            "qps": qps,
            "perf_data_file": perf_data_file,
            "report_file": report_file,
            "flamegraph_file": fg_file,
        }

        conn.close()

    # Save summary
    summary_file = os.path.join(output_dir, "phase2_pagefault_results.json")
    with open(summary_file, "w") as f:
        json.dump(results, f, indent=2)
    log(f"\nPhase 2 results saved to {summary_file}")
    return results


# ═══════════════════════════════════════════════════════════════════════════════
#  Phase 3: Differential Flamegraph (HNSW vs DiskANN)
# ═══════════════════════════════════════════════════════════════════════════════

def run_phase3_differential_flamegraph(queries, output_dir):
    """Generate cpu-clock flamegraphs and produce differential flamegraphs."""
    log("=" * 72)
    log("PHASE 3: Differential Flamegraphs (HNSW vs DiskANN)")
    log("=" * 72)

    ops_class, dist_op = DISTANCE_OPS[DATASET["distance"]]
    band = "band_0.992"
    points = INVESTIGATION_POINTS[band]
    folded_files = {}

    for idx_name, search_param in points:
        cfg = INDEX_CONFIGS[idx_name]
        label = f"{idx_name}_sv{search_param}"
        log(f"\n--- CPU Profiling: {label} ({band}) ---")

        # Connect and get PID
        conn = connect()
        with conn.cursor() as cur:
            cur.execute("SELECT pg_backend_pid();")
            backend_pid = cur.fetchone()[0]
        log(f"  Backend PID: {backend_pid}")

        # Set search parameter
        with conn.cursor() as cur:
            cur.execute(f"SET {cfg['search_param_name']} = {search_param};")
        conn.commit()

        # Warmup
        log(f"  Warming up...")
        with conn.cursor() as cur:
            for i in range(WARMUP_QUERIES):
                vec_str = "[" + ",".join(str(x) for x in queries[i]) + "]"
                cur.execute(f"""
                    SELECT id FROM {TABLE_NAME}
                    ORDER BY embedding {dist_op} '{vec_str}'::vector
                    LIMIT {K};
                """)
                cur.fetchall()

        # Start perf record with cpu-clock
        perf_data_file = os.path.join(output_dir, f"perf_cpuclock_{label}.data")
        perf_cmd = [
            "perf", "record",
            "-e", "cpu-clock",
            "-g",
            "-F", str(PERF_RECORD_FREQ),
            "-p", str(backend_pid),
            "-o", perf_data_file,
        ]
        log(f"  Starting perf record: cpu-clock @ {PERF_RECORD_FREQ}Hz")
        perf_proc = subprocess.Popen(perf_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(1)

        # Run queries
        log(f"  Running queries for {PERF_RECORD_DURATION}s...")
        query_count = 0
        t_start = time.time()
        with conn.cursor() as cur:
            while time.time() - t_start < PERF_RECORD_DURATION:
                qi = query_count % len(queries)
                vec_str = "[" + ",".join(str(x) for x in queries[qi]) + "]"
                cur.execute(f"""
                    SELECT id FROM {TABLE_NAME}
                    ORDER BY embedding {dist_op} '{vec_str}'::vector
                    LIMIT {K};
                """)
                cur.fetchall()
                query_count += 1
        elapsed = time.time() - t_start
        qps = query_count / elapsed

        # Stop perf
        log(f"  Stopping perf ({query_count} queries, {qps:.1f} QPS)...")
        perf_proc.send_signal(signal.SIGINT)
        try:
            perf_proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            perf_proc.kill()
            perf_proc.wait()

        # Generate folded stacks
        folded_file = os.path.join(output_dir, f"cpuclock_folded_{label}.txt")
        try:
            stackcollapse = os.path.join(FLAMEGRAPH_DIR, "stackcollapse-perf.pl")

            perf_script = subprocess.run(
                ["perf", "script", "-i", perf_data_file],
                capture_output=True, text=True, timeout=120
            )
            collapse = subprocess.run(
                ["perl", stackcollapse],
                input=perf_script.stdout,
                capture_output=True, text=True, timeout=60
            )
            with open(folded_file, "w") as f:
                f.write(collapse.stdout)
            folded_files[idx_name] = folded_file
            log(f"  Folded stacks saved to {folded_file}")
        except Exception as e:
            log(f"  WARNING: stackcollapse failed: {e}")

        conn.close()

    # Generate differential flamegraphs (DiskANN vs HNSW)
    log("\n--- Generating Differential Flamegraphs ---")
    difffolded = os.path.join(FLAMEGRAPH_DIR, "difffolded.pl")
    flamegraph = os.path.join(FLAMEGRAPH_DIR, "flamegraph.pl")

    if "hnsw_m32" in folded_files:
        hnsw_folded = folded_files["hnsw_m32"]

        for da_name in ["diskann_r32", "diskann_r64"]:
            if da_name not in folded_files:
                continue
            da_folded = folded_files[da_name]
            diff_svg = os.path.join(output_dir, f"diff_flamegraph_{da_name}_vs_hnsw.svg")

            try:
                # difffolded.pl generates a diff file
                diff_result = subprocess.run(
                    ["perl", difffolded, hnsw_folded, da_folded],
                    capture_output=True, text=True, timeout=60
                )

                # Save diff folded for reference
                diff_folded_file = os.path.join(output_dir, f"diff_folded_{da_name}_vs_hnsw.txt")
                with open(diff_folded_file, "w") as f:
                    f.write(diff_result.stdout)

                # Generate differential flamegraph
                # Red = more in DiskANN, blue = more in HNSW
                fg_result = subprocess.run(
                    ["perl", flamegraph,
                     "--title", f"Differential: {da_name} vs HNSW (red=more in DiskANN)",
                     "--negate"],
                    input=diff_result.stdout,
                    capture_output=True, text=True, timeout=60
                )
                with open(diff_svg, "w") as f:
                    f.write(fg_result.stdout)
                log(f"  Differential flamegraph: {diff_svg}")
            except Exception as e:
                log(f"  WARNING: diff flamegraph for {da_name} failed: {e}")

    return folded_files


# ═══════════════════════════════════════════════════════════════════════════════
#  Phase 4: PG Wait Event Sampling
# ═══════════════════════════════════════════════════════════════════════════════

def run_phase4_wait_events(queries, output_dir):
    """Poll pg_stat_activity during query execution to capture wait events."""
    log("=" * 72)
    log("PHASE 4: PG Wait Event Sampling")
    log("=" * 72)

    ops_class, dist_op = DISTANCE_OPS[DATASET["distance"]]
    results = {}

    for band_name, points in INVESTIGATION_POINTS.items():
        for idx_name, search_param in points:
            cfg = INDEX_CONFIGS[idx_name]
            label = f"{idx_name}_sv{search_param}"
            log(f"\n--- Wait Events: {label} ({band_name}) ---")

            # Connection for queries
            query_conn = connect()
            with query_conn.cursor() as cur:
                cur.execute("SELECT pg_backend_pid();")
                backend_pid = cur.fetchone()[0]
            log(f"  Backend PID: {backend_pid}")

            # Set search parameter
            with query_conn.cursor() as cur:
                cur.execute(f"SET {cfg['search_param_name']} = {search_param};")
            query_conn.commit()

            # Connection for monitoring (separate connection)
            monitor_conn = connect()

            # Warmup
            log(f"  Warming up...")
            with query_conn.cursor() as cur:
                for i in range(WARMUP_QUERIES):
                    vec_str = "[" + ",".join(str(x) for x in queries[i]) + "]"
                    cur.execute(f"""
                        SELECT id FROM {TABLE_NAME}
                        ORDER BY embedding {dist_op} '{vec_str}'::vector
                        LIMIT {K};
                    """)
                    cur.fetchall()

            # Start wait event polling in a separate thread
            wait_events = []
            stop_polling = threading.Event()

            def poll_wait_events():
                while not stop_polling.is_set():
                    try:
                        with monitor_conn.cursor() as cur:
                            cur.execute(f"""
                                SELECT wait_event_type, wait_event, state, query
                                FROM pg_stat_activity
                                WHERE pid = {backend_pid};
                            """)
                            row = cur.fetchone()
                            if row:
                                wait_events.append({
                                    "ts": time.time(),
                                    "wait_event_type": row[0],
                                    "wait_event": row[1],
                                    "state": row[2],
                                })
                    except Exception:
                        pass
                    time.sleep(WAIT_EVENT_POLL_INTERVAL)

            poll_thread = threading.Thread(target=poll_wait_events, daemon=True)
            poll_thread.start()

            # Run query batches
            total_queries = WAIT_EVENT_BATCH_SIZE * WAIT_EVENT_QUERY_BATCHES
            log(f"  Running {total_queries} queries with wait event polling...")
            query_count = 0
            t_start = time.time()

            with query_conn.cursor() as cur:
                for batch in range(WAIT_EVENT_QUERY_BATCHES):
                    for j in range(WAIT_EVENT_BATCH_SIZE):
                        qi = query_count % len(queries)
                        vec_str = "[" + ",".join(str(x) for x in queries[qi]) + "]"
                        cur.execute(f"""
                            SELECT id FROM {TABLE_NAME}
                            ORDER BY embedding {dist_op} '{vec_str}'::vector
                            LIMIT {K};
                        """)
                        cur.fetchall()
                        query_count += 1

            elapsed = time.time() - t_start
            qps = query_count / elapsed

            # Stop polling
            stop_polling.set()
            poll_thread.join(timeout=5)

            # Analyze wait events
            event_counts = {}
            active_count = 0
            idle_count = 0
            for evt in wait_events:
                state = evt["state"]
                wet = evt["wait_event_type"]
                we = evt["wait_event"]

                if state == "active":
                    active_count += 1
                    if wet and we:
                        key = f"{wet}:{we}"
                        event_counts[key] = event_counts.get(key, 0) + 1
                else:
                    idle_count += 1

            # Sort by frequency
            sorted_events = sorted(event_counts.items(), key=lambda x: x[1], reverse=True)

            log(f"  {query_count} queries in {elapsed:.1f}s ({qps:.1f} QPS)")
            log(f"  Wait event samples: {len(wait_events)} total, "
                f"{active_count} active, {idle_count} idle")
            if sorted_events:
                log(f"  Top wait events during active queries:")
                for evt, count in sorted_events[:10]:
                    pct = count / max(active_count, 1) * 100
                    log(f"    {evt}: {count} ({pct:.1f}%)")
            else:
                log(f"  No wait events captured during active queries (CPU-bound)")

            results[label] = {
                "index": idx_name,
                "search_param": search_param,
                "band": band_name,
                "query_count": query_count,
                "elapsed_s": elapsed,
                "qps": qps,
                "total_samples": len(wait_events),
                "active_samples": active_count,
                "idle_samples": idle_count,
                "wait_events": dict(sorted_events),
            }

            # Save raw events
            events_file = os.path.join(output_dir, f"wait_events_{label}.json")
            with open(events_file, "w") as f:
                json.dump(wait_events, f)

            query_conn.close()
            monitor_conn.close()

    # Save summary
    summary_file = os.path.join(output_dir, "phase4_wait_events.json")
    with open(summary_file, "w") as f:
        json.dump(results, f, indent=2)
    log(f"\nPhase 4 results saved to {summary_file}")
    return results


# ═══════════════════════════════════════════════════════════════════════════════
#  Report Generation
# ═══════════════════════════════════════════════════════════════════════════════

def generate_report(output_dir, phase1_results=None, phase2_results=None, phase4_results=None):
    """Generate a markdown summary report."""
    log("\nGenerating Round 2 report...")
    report_path = os.path.join(output_dir, "round2_report.md")

    with open(report_path, "w") as f:
        f.write("# Perf Profiling Round 2 — Deep Dive Results\n\n")
        f.write(f"**Date:** {time.strftime('%Y-%m-%d %H:%M')}\n")
        f.write(f"**VM:** Azure Standard_D32s_v6\n")
        f.write(f"**PostgreSQL 17.7** — pgvector 0.8.1 (HNSW), pg_diskann 0.6.3\n\n")

        # Phase 1: Buffer distribution
        if phase1_results:
            f.write("## Phase 1: Per-Query Buffer Distribution\n\n")
            f.write("| Config | Recall | Buf Mean | Buf Median | Buf P5 | Buf P95 | Buf Min | Buf Max | Buf Std | Latency Mean (ms) |\n")
            f.write("|--------|--------|----------|-----------|--------|---------|---------|---------|---------|-------------------|\n")

            for label, stats in sorted(phase1_results.items()):
                bh = stats["shared_hit"]
                et = stats["exec_time_ms"]
                f.write(f"| {label} | {stats['overall_recall']:.4f} | "
                        f"{bh['mean']:.0f} | {bh['median']:.0f} | "
                        f"{bh['p5']:.0f} | {bh['p95']:.0f} | "
                        f"{bh['min']} | {bh['max']} | "
                        f"{bh['std']:.0f} | {et['mean']:.2f} |\n")

            f.write("\n### Key Observations\n\n")
            f.write("- Buffer hit variance indicates whether some queries trigger scattered access patterns\n")
            f.write("- High max/P95 relative to mean suggests outlier queries with expensive graph walks\n")
            f.write("- DiskANN's buffer hit distribution spread may explain the page fault explosion at high recall\n\n")

        # Phase 2: Page fault stacks
        if phase2_results:
            f.write("## Phase 2: Page Fault Call Stacks\n\n")
            for label, r in phase2_results.items():
                f.write(f"### {label}\n\n")
                f.write(f"- Queries: {r['query_count']}, QPS: {r['qps']:.1f}\n")
                f.write(f"- Report: [{os.path.basename(r['report_file'])}]({os.path.basename(r['report_file'])})\n")
                f.write(f"- Flamegraph: [{os.path.basename(r['flamegraph_file'])}]({os.path.basename(r['flamegraph_file'])})\n\n")

        # Phase 4: Wait events
        if phase4_results:
            f.write("## Phase 4: PG Wait Event Sampling\n\n")
            f.write("| Config | QPS | Samples | Active | Top Wait Event | Count | % |\n")
            f.write("|--------|-----|---------|--------|----------------|-------|---|\n")

            for label, stats in sorted(phase4_results.items()):
                top_event = "-"
                top_count = 0
                top_pct = 0
                if stats["wait_events"]:
                    top_event = list(stats["wait_events"].keys())[0]
                    top_count = list(stats["wait_events"].values())[0]
                    top_pct = top_count / max(stats["active_samples"], 1) * 100

                f.write(f"| {label} | {stats['qps']:.0f} | "
                        f"{stats['total_samples']} | {stats['active_samples']} | "
                        f"{top_event} | {top_count} | {top_pct:.1f}% |\n")
            f.write("\n")

    log(f"Report saved to {report_path}")


# ═══════════════════════════════════════════════════════════════════════════════
#  Main
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="DiskANN Profiling Round 2")
    parser.add_argument("--phase", type=int, choices=[1, 2, 3, 4],
                        help="Run specific phase only (1=buffers, 2=pagefaults, 3=diffflame, 4=waitevents)")
    parser.add_argument("--skip-load", action="store_true", help="Skip data loading (table must exist)")
    parser.add_argument("--skip-tune", action="store_true", help="Skip PG tuning")
    parser.add_argument("--skip-build", action="store_true", help="Skip index builds (reuse existing)")
    parser.add_argument("--output-dir", type=str, default=OUTPUT_DIR, help="Output directory")
    args = parser.parse_args()

    output_dir = args.output_dir
    os.makedirs(output_dir, exist_ok=True)

    log(f"DiskANN Profiling Round 2")
    log(f"Output directory: {output_dir}")
    log(f"Phase: {'all' if args.phase is None else args.phase}")

    # Setup
    if not args.skip_tune:
        tune_postgresql()

    if not args.skip_load:
        load_table_if_needed()

    # Load queries and ground truth
    log("Loading query vectors and ground truth...")
    queries, gt_neighbors = load_dataset()
    log(f"  {len(queries)} queries, ground truth K={gt_neighbors.shape[1]}")

    # Build indexes if needed
    build_indexes(skip_build=args.skip_build)

    # Run phases
    phase1_results = None
    phase2_results = None
    phase4_results = None

    if args.phase is None or args.phase == 1:
        phase1_results = run_phase1_buffer_distribution(queries, gt_neighbors, output_dir)

    if args.phase is None or args.phase == 2:
        phase2_results = run_phase2_page_fault_profiling(queries, output_dir)

    if args.phase is None or args.phase == 3:
        run_phase3_differential_flamegraph(queries, output_dir)

    if args.phase is None or args.phase == 4:
        phase4_results = run_phase4_wait_events(queries, output_dir)

    # Generate report
    generate_report(output_dir, phase1_results, phase2_results, phase4_results)

    log("\n" + "=" * 72)
    log("Round 2 profiling complete!")
    log("=" * 72)


if __name__ == "__main__":
    main()
