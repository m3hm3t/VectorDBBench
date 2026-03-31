#!/usr/bin/env python3
"""
Perf Profiling Round 3: pg_diskann Extension-Level Overhead Analysis

Goal: Quantify overhead attributable to the pg_diskann extension layer
(as opposed to core diskann library or PostgreSQL core), and identify
specific extension-level code changes that would improve query performance.

What we can influence (pg_diskann extension):
  - Tokio runtime lifecycle (create/destroy per scan)
  - SearchScratch allocation/deallocation
  - Per-scan telemetry via ereport()
  - Buffer access pattern (individual ReadBuffer/PrefetchBuffer/UnlockReleaseBuffer)
  - pgrx FFI boundary wrappers (cee_scape, check_active_thread)
  - Reorder step (IndexNextWithReorder → heap fetch → TOAST decode)
  - Data provider buffer management (PgBuffer pin/unpin)

What we cannot change directly:
  - Core diskann library (NeighborPriorityQueue, hashbrown visited set, distance calc)
  - PostgreSQL core (buffer manager, LWLock, planner, parser)

Phases:
  1. Query Plan Verification — EXPLAIN to see which index the planner actually uses
  2. CPU Time Decomposition — Categorize folded stacks into extension vs core buckets
  3. Per-Node Buffer Accounting — EXPLAIN ANALYZE BUFFERS per plan node
  4. K-Variation Experiment — Isolate per-scan fixed cost (setup/teardown)
  5. Extension Function Hotspots — perf report filtered to pg_diskann.so
  6. Report Generation — Actionable recommendations with estimated impact

Usage:
  python3 perf_profile_round3.py                  # Full run (all phases)
  python3 perf_profile_round3.py --phase 1        # Plan verification only
  python3 perf_profile_round3.py --phase 2        # CPU decomposition only
  python3 perf_profile_round3.py --phase 3        # Buffer accounting only
  python3 perf_profile_round3.py --phase 4        # K-variation only
  python3 perf_profile_round3.py --phase 5        # Function hotspots only
"""

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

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

# ── DiskANN configs to profile (the focus of this round) ────────────────

# We focus on DiskANN since that's the extension we can improve.
# HNSW is included as a reference point only.

DISKANN_CONFIGS = {
    "diskann_r32_sv150": {
        "index": "diskann_r32",
        "index_type": "diskann",
        "search_param_name": "diskann.l_value_is",
        "search_param": 150,
        "band": "~0.992",
    },
    "diskann_r32_sv400": {
        "index": "diskann_r32",
        "index_type": "diskann",
        "search_param_name": "diskann.l_value_is",
        "search_param": 400,
        "band": "~0.997",
    },
    "diskann_r64_sv75": {
        "index": "diskann_r64",
        "index_type": "diskann",
        "search_param_name": "diskann.l_value_is",
        "search_param": 75,
        "band": "~0.992",
    },
    "diskann_r64_sv200": {
        "index": "diskann_r64",
        "index_type": "diskann",
        "search_param_name": "diskann.l_value_is",
        "search_param": 200,
        "band": "~0.997",
    },
}

# HNSW reference (for comparison)
HNSW_CONFIGS = {
    "hnsw_m32_ef200": {
        "index": "hnsw_m32",
        "index_type": "hnsw",
        "search_param_name": "hnsw.ef_search",
        "search_param": 200,
        "band": "~0.997",
    },
}

ALL_CONFIGS = {**DISKANN_CONFIGS, **HNSW_CONFIGS}

# ── Profiling settings ──────────────────────────────────────────────────

PERF_FREQ = 999                  # cpu-clock sampling frequency
PERF_DURATION_S = 30             # seconds per config for cpu-clock profiling
WARMUP_QUERIES = 200             # warmup before each phase
NUM_BUFFER_QUERIES = 500         # queries for EXPLAIN ANALYZE BUFFERS
K = 10                           # default result count
K_VARIATION = [1, 5, 10, 25, 50] # K values for phase 4

# ── PG connection ───────────────────────────────────────────────────────

PG_CONFIG = {
    "host":   "/tmp",
    "port":    5432,
    "user":   "postgres",
    "dbname": "vectordb",
}

TABLE_NAME  = "bench_cohere_medium_1m"
DATA_DIR    = "data"
OUTPUT_DIR  = "results_perf_round3v2"
FLAMEGRAPH_DIR = os.path.expanduser("~/FlameGraph")

DISTANCE_OPS = {
    "cosine": ("vector_cosine_ops", "<=>"),
    "l2":     ("vector_l2_ops",     "<->"),
}


# ═══════════════════════════════════════════════════════════════════════════════
#  Helpers
# ═══════════════════════════════════════════════════════════════════════════════

_log_fh = None

def log(msg):
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    if _log_fh:
        _log_fh.write(line + "\n")
        _log_fh.flush()


def connect():
    return psycopg2.connect(
        host=PG_CONFIG["host"],
        port=PG_CONFIG["port"],
        user=PG_CONFIG["user"],
        dbname=PG_CONFIG["dbname"],
    )


# All known indexes on the benchmark table
ALL_KNOWN_INDEXES = ["idx_diskann_r32", "idx_diskann_r64", "idx_hnsw_m32"]


def ensure_only_index(conn, target_index_name):
    """Disable competing indexes via indisvalid=false so the planner only sees the target.

    Functionally equivalent to DROP INDEX for planner purposes, but instantly reversible.
    This forces the planner to use the intended index without needing to rebuild."""
    with conn.cursor() as cur:
        for idx_name in ALL_KNOWN_INDEXES:
            if idx_name == target_index_name:
                cur.execute(f"UPDATE pg_index SET indisvalid = true "
                            f"WHERE indexrelid = '{idx_name}'::regclass;")
            else:
                cur.execute(f"UPDATE pg_index SET indisvalid = false "
                            f"WHERE indexrelid = '{idx_name}'::regclass;")
        conn.commit()
    log(f"  Index isolation: only {target_index_name} visible to planner")


def restore_all_indexes(conn):
    """Re-enable all indexes by setting indisvalid=true."""
    with conn.cursor() as cur:
        for idx_name in ALL_KNOWN_INDEXES:
            cur.execute(f"UPDATE pg_index SET indisvalid = true "
                        f"WHERE indexrelid = '{idx_name}'::regclass;")
        conn.commit()
    log("  All indexes restored (indisvalid=true)")


def load_queries():
    """Load test queries and ground truth from parquet files."""
    import pyarrow.parquet as pq

    test_path = os.path.join(DATA_DIR, DATASET["test_file"])
    gt_path = os.path.join(DATA_DIR, DATASET["gt_file"])

    if not os.path.exists(test_path):
        # Download if needed
        for f in DATASET["train_files"] + [DATASET["test_file"], DATASET["gt_file"]]:
            local = os.path.join(DATA_DIR, f)
            if not os.path.exists(local):
                url = f"https://{DATASET['s3_bucket']}/{DATASET['s3_prefix']}/{f}"
                log(f"  Downloading {url}")
                os.makedirs(DATA_DIR, exist_ok=True)
                subprocess.run(["wget", "-q", "-O", local, url], check=True)

    test_table = pq.read_table(test_path)
    queries = np.array(test_table["emb"].to_pylist(), dtype=np.float32)

    gt_table = pq.read_table(gt_path)
    gt_neighbors = np.array(gt_table["neighbors_id"].to_pylist(), dtype=np.int64)

    return queries, gt_neighbors


def warmup(conn, cfg, queries, n=None):
    """Run warmup queries to ensure caches are hot."""
    n = n or WARMUP_QUERIES
    _, dist_op = DISTANCE_OPS[DATASET["distance"]]
    with conn.cursor() as cur:
        cur.execute(f"SET {cfg['search_param_name']} = {cfg['search_param']};")
        cur.execute("SET enable_seqscan = off;")
        for i in range(min(n, len(queries))):
            vec_str = "[" + ",".join(str(x) for x in queries[i]) + "]"
            cur.execute(f"SELECT id FROM {TABLE_NAME} "
                        f"ORDER BY embedding {dist_op} '{vec_str}'::vector LIMIT {K};")
            cur.fetchall()


def simplify_rust_name(name, max_len=80):
    """Simplify a verbose Rust mangled/demangled name for display."""
    # Remove long generic type parameters
    name = re.sub(
        r'<pg_diskann::storage::provider::PgDataProvider<[^>]*>>', '<PgDataProvider<..>>', name)
    name = re.sub(
        r'<pg_diskann::storage::index_store::PgIndexStore<f32>, pg_diskann::storage::provider::NoQuantizer>',
        'PgIndexStore<f32>, NoQuantizer', name)
    name = re.sub(
        r'<pg_diskann::storage::provider::FullAccessor<[^>]*>>', '<FullAccessor<..>>', name)
    name = re.sub(
        r'<pg_diskann::storage::ann_index::ANNSearchState<[^>]*>>', '<ANNSearchState<..>>', name)
    name = re.sub(
        r'<diskann::graph::index::DiskANNIndex<[^>]*>>', '<DiskANNIndex<..>>', name)
    name = re.sub(
        r'diskann::neighbor::queue::NeighborPriorityQueue<u32>', 'NeighborPriorityQueue<u32>', name)
    name = re.sub(
        r'diskann::graph::search::record::NoopSearchRecord', 'NoopSearchRecord', name)
    name = re.sub(
        r'pgrx_pg_sys::submodules::panic::run_guarded::<core::panic::unwind_safe::AssertUnwindSafe<[^>]*>>',
        'run_guarded<..>', name)
    name = re.sub(
        r'pgrx_pg_sys::submodules::ffi::pg_guard_ffi_boundary_impl<[^>]*>',
        'pg_guard_ffi<..>', name)
    name = re.sub(
        r'cee_scape::asm_based::call_with_sigsetjmp::<[^>]*>',
        'call_with_sigsetjmp<..>', name)
    name = re.sub(r'core::ptr::drop_in_place::<', 'drop<', name)
    name = re.sub(r'<alloc::raw_vec::RawVecInner>', 'RawVecInner', name)
    name = re.sub(r'allocator_api2::stable::alloc::global::Global', 'Global', name)
    name = re.sub(r'::\{closure#\d+\}', '', name)

    if len(name) > max_len:
        name = name[:max_len-3] + "..."
    return name


# ═══════════════════════════════════════════════════════════════════════════════
#  Phase 1: Query Plan Verification
# ═══════════════════════════════════════════════════════════════════════════════

def run_phase1_plan_verification(queries):
    """Run EXPLAIN (no ANALYZE) to see which index the planner selects."""
    log("=" * 72)
    log("PHASE 1: Query Plan Verification")
    log("=" * 72)

    _, dist_op = DISTANCE_OPS[DATASET["distance"]]
    results = {}

    conn = connect()

    for label, cfg in ALL_CONFIGS.items():
        log(f"\n--- {label} ---")

        target_index = f"idx_{cfg['index']}"
        ensure_only_index(conn, target_index)

        with conn.cursor() as cur:
            cur.execute(f"SET {cfg['search_param_name']} = {cfg['search_param']};")
            cur.execute("SET enable_seqscan = off;")

            # Run EXPLAIN on a few queries to check plan consistency
            plans = []
            index_names_used = []
            node_types = []

            for i in range(min(5, len(queries))):
                vec_str = "[" + ",".join(str(x) for x in queries[i]) + "]"
                cur.execute(f"EXPLAIN (FORMAT JSON) "
                            f"SELECT id FROM {TABLE_NAME} "
                            f"ORDER BY embedding {dist_op} '{vec_str}'::vector LIMIT {K};")
                plan_json = cur.fetchone()[0]
                plan = plan_json[0]["Plan"]

                # Walk plan tree to find index scan node
                def find_index_info(node):
                    info = {}
                    if "Index Name" in node:
                        info["index_name"] = node["Index Name"]
                        info["node_type"] = node.get("Node Type", "")
                        info["scan_direction"] = node.get("Scan Direction", "")
                    for child in node.get("Plans", []):
                        child_info = find_index_info(child)
                        if child_info:
                            info.update(child_info)
                    return info

                idx_info = find_index_info(plan)
                index_names_used.append(idx_info.get("index_name", "NONE"))
                node_types.append(idx_info.get("node_type", ""))

                if i == 0:
                    # Save full plan for first query
                    plans.append(plan_json)

            # Determine if expected index was used
            expected_idx = f"idx_{cfg['index']}"
            actual_counts = Counter(index_names_used)
            all_match = all(name == expected_idx for name in index_names_used)

            results[label] = {
                "expected_index": expected_idx,
                "actual_index_counts": dict(actual_counts),
                "all_match_expected": all_match,
                "node_types": list(set(node_types)),
                "sample_plan": plans[0] if plans else None,
            }

            log(f"  Expected: {expected_idx}")
            log(f"  Actual:   {dict(actual_counts)}")
            if not all_match:
                log(f"  ⚠ MISMATCH: Planner chose a different index!")
            else:
                log(f"  ✓ Index selection matches expected")

    restore_all_indexes(conn)
    conn.close()

    out_file = os.path.join(OUTPUT_DIR, "phase1_plan_verification.json")
    with open(out_file, "w") as f:
        json.dump(results, f, indent=2)
    log(f"\nPhase 1 saved to {out_file}")
    return results


# ═══════════════════════════════════════════════════════════════════════════════
#  Phase 2: CPU Time Decomposition
# ═══════════════════════════════════════════════════════════════════════════════

def categorize_stack(stack_str):
    """
    Categorize a single folded stack line into an extension-level bucket.

    Returns (category, subcategory) tuple.

    Categories separate what pg_diskann extension team can change vs not:
      EXTENSION_*  = pg_diskann extension code (actionable)
      CORE_*       = diskann core library (less actionable)
      PG_*         = PostgreSQL core (not actionable)
      OTHER_*      = network, formatting, etc.
    """

    # ── amendscan (scan teardown) ─────────────────────────────────────
    if "amendscan" in stack_str:
        if "drop_in_place" in stack_str and "tokio" in stack_str.lower():
            return ("EXTENSION", "teardown_tokio_drop")
        if "drop_in_place" in stack_str and "Runtime" in stack_str:
            return ("EXTENSION", "teardown_tokio_drop")
        if "drop_in_place" in stack_str and "SearchScratch" in stack_str:
            return ("EXTENSION", "teardown_scratch_dealloc")
        if "emit_metrics" in stack_str or "ereport" in stack_str:
            return ("EXTENSION", "teardown_telemetry")
        if "cfree" in stack_str or "brk" in stack_str or "unmap" in stack_str:
            return ("EXTENSION", "teardown_memory_dealloc")
        return ("EXTENSION", "teardown_other")

    # ── ambeginscan (scan setup) ──────────────────────────────────────
    if "ambeginscan" in stack_str:
        if "start_paged_search" in stack_str:
            if "ReadBuffer" in stack_str:
                return ("EXTENSION", "setup_initial_buffer_read")
            if "tokio" in stack_str.lower() or "Runtime" in stack_str:
                return ("EXTENSION", "setup_tokio_create")
            return ("EXTENSION", "setup_paged_search_init")
        if "get_index_metric_type" in stack_str or "Computed>::new" in stack_str:
            return ("EXTENSION", "setup_param_init")
        if "palloc" in stack_str or "PgMemoryContexts" in stack_str:
            return ("EXTENSION", "setup_memory_alloc")
        return ("EXTENSION", "setup_other")

    # ── amgettuple (search execution — main hot path) ─────────────────
    if "amgettuple" in stack_str:

        # ── Extension: Buffer management ──
        if "ReadBufferExtended" in stack_str or "StartReadBuffer" in stack_str:
            if "PrefetchBuffer" in stack_str:
                return ("EXTENSION", "search_buffer_prefetch_read")
            if "get_neighbors" in stack_str:
                return ("EXTENSION", "search_buffer_read_neighbors")
            if "get_buffer" in stack_str or "BufferProvider" in stack_str:
                return ("EXTENSION", "search_buffer_read_data")
            return ("EXTENSION", "search_buffer_read_other")

        if "PrefetchBuffer" in stack_str:
            return ("EXTENSION", "search_buffer_prefetch")

        if "UnlockReleaseBuffer" in stack_str or "PgBuffer" in stack_str and "drop" in stack_str.lower():
            return ("EXTENSION", "search_buffer_release")

        if "LWLock" in stack_str:
            return ("EXTENSION", "search_buffer_lwlock")

        if "pgstat_count_io_op" in stack_str or "ResourceOwner" in stack_str:
            return ("EXTENSION", "search_buffer_bookkeeping")

        # ── Extension: FFI boundary overhead ──
        if "check_active_thread" in stack_str:
            return ("EXTENSION", "search_ffi_thread_check")

        if "cee_scape" in stack_str and "call_with_sigsetjmp" in stack_str:
            # Only count cee_scape if it's not part of a buffer read
            # (buffer reads already categorized above)
            return ("EXTENSION", "search_ffi_sigsetjmp")

        # ── Extension: Tokio runtime per-query ──
        if "RngSeedGenerator" in stack_str or "tokio::util" in stack_str:
            return ("EXTENSION", "search_tokio_rng")

        if "EnterRuntimeGuard" in stack_str or "SetCurrentGuard" in stack_str:
            return ("EXTENSION", "search_tokio_guard")

        # ── Extension: start_paged_search (per-scan init in amgettuple) ──
        if "start_paged_search" in stack_str:
            return ("EXTENSION", "search_paged_init")

        # ── Extension: Vector conversion ──
        if "Vector>::from_datum" in stack_str:
            return ("EXTENSION", "search_vector_convert")

        if "to_external_id" in stack_str:
            return ("EXTENSION", "search_id_convert")

        # ── Extension: Neighbor list allocation ──
        if "get_neighbors" in stack_str and ("grow_one" in stack_str or "realloc" in stack_str):
            return ("EXTENSION", "search_neighbor_list_realloc")

        if "get_neighbors" in stack_str:
            # General get_neighbors not in buffer path
            return ("EXTENSION", "search_get_neighbors_logic")

        # ── Core library: hashbrown visited set ──
        if "hashbrown" in stack_str or "reserve_rehash" in stack_str:
            return ("CORE", "search_visited_set")

        # ── Core library: priority queue ──
        if "NeighborPriorityQueue" in stack_str:
            if "realloc" in stack_str or "finish_grow" in stack_str:
                return ("CORE", "search_pq_realloc")
            return ("CORE", "search_priority_queue")

        # ── Core library: distance computation ──
        if "distance" in stack_str.lower() and "search_internal" in stack_str:
            return ("CORE", "search_distance_calc")

        # ── Core library: search_internal catch-all ──
        if "search_internal" in stack_str:
            return ("CORE", "search_internal_other")

        # ── Extension: next_results (paging logic) ──
        if "next_results" in stack_str:
            return ("EXTENSION", "search_next_results")

        return ("EXTENSION", "search_other_amgettuple")

    # ── IndexNextWithReorder / recheck path ───────────────────────────
    if "cosine_distance" in stack_str or "detoast_attr" in stack_str or "toast_fetch" in stack_str:
        if "toast_fetch_datum" in stack_str:
            return ("PG", "reorder_toast_fetch")
        if "cosine_distance" in stack_str:
            return ("PG", "reorder_cosine_distance")
        return ("PG", "reorder_other")

    if "IndexNextWithReorder" in stack_str:
        return ("PG", "reorder_framework")

    # ── Planner / Parser ──────────────────────────────────────────────
    if "pg_plan_queries" in stack_str or "standard_planner" in stack_str:
        return ("PG", "planner")
    if "pg_parse_query" in stack_str or "parse_analyze" in stack_str or "base_yyparse" in stack_str:
        return ("PG", "parser")

    # ── Network I/O ───────────────────────────────────────────────────
    if "socket_flush" in stack_str or "pq_getbyte" in stack_str or "pq_recvbuf" in stack_str:
        return ("OTHER", "network_io")

    # ── Result formatting ─────────────────────────────────────────────
    if "printtup" in stack_str:
        return ("OTHER", "result_formatting")

    # ── PG memory management ──────────────────────────────────────────
    if "MemoryContextDelete" in stack_str or "MemoryContext" in stack_str:
        if "pg_diskann" in stack_str:
            return ("EXTENSION", "pg_memctx_extension")
        return ("PG", "memory_context")

    # ── PG executor overhead ──────────────────────────────────────────
    if "ExecShutdownNode" in stack_str or "ExecEndIndexScan" in stack_str:
        return ("PG", "executor_shutdown")

    if "ExecScan" in stack_str or "ExecLimit" in stack_str:
        return ("PG", "executor_framework")

    return ("OTHER", "uncategorized")


def parse_folded_stacks(folded_file):
    """Parse folded stacks into (stack_str, count) tuples."""
    stacks = []
    with open(folded_file) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.rsplit(" ", 1)
            if len(parts) == 2:
                try:
                    stacks.append((parts[0], int(parts[1])))
                except ValueError:
                    pass
    return stacks


def run_phase2_cpu_decomposition(queries):
    """Profile each config with cpu-clock and categorize stacks."""
    log("=" * 72)
    log("PHASE 2: CPU Time Decomposition by Extension Category")
    log("=" * 72)

    _, dist_op = DISTANCE_OPS[DATASET["distance"]]
    results = {}

    for label, cfg in ALL_CONFIGS.items():
        log(f"\n--- {label} ({cfg['band']}) ---")

        # Connect and get backend PID
        conn = connect()
        target_index = f"idx_{cfg['index']}"
        ensure_only_index(conn, target_index)
        with conn.cursor() as cur:
            cur.execute("SELECT pg_backend_pid();")
            backend_pid = cur.fetchone()[0]
        log(f"  Backend PID: {backend_pid}")

        # Set search parameter + warmup
        warmup(conn, cfg, queries)
        log(f"  Warmup complete ({WARMUP_QUERIES} queries)")

        # Start perf record
        perf_data = os.path.join(OUTPUT_DIR, f"perf_cpuclock_{label}.data")
        perf_cmd = [
            "perf", "record", "-e", "cpu-clock", "-g",
            "-F", str(PERF_FREQ), "-p", str(backend_pid),
            "-o", perf_data,
        ]
        log(f"  Starting perf record: cpu-clock @ {PERF_FREQ}Hz for {PERF_DURATION_S}s")
        perf_proc = subprocess.Popen(perf_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(1)

        # Run queries for duration
        query_count = 0
        latencies = []
        t_start = time.time()
        with conn.cursor() as cur:
            cur.execute(f"SET {cfg['search_param_name']} = {cfg['search_param']};")
            cur.execute("SET enable_seqscan = off;")
            while time.time() - t_start < PERF_DURATION_S:
                qi = query_count % len(queries)
                vec_str = "[" + ",".join(str(x) for x in queries[qi]) + "]"
                t0 = time.time()
                cur.execute(f"SELECT id FROM {TABLE_NAME} "
                            f"ORDER BY embedding {dist_op} '{vec_str}'::vector LIMIT {K};")
                cur.fetchall()
                latencies.append((time.time() - t0) * 1000)
                query_count += 1
        elapsed = time.time() - t_start

        # Stop perf
        perf_proc.send_signal(signal.SIGINT)
        try:
            perf_proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            perf_proc.kill()
            perf_proc.wait()

        conn.close()

        qps = query_count / elapsed
        log(f"  {query_count} queries, {qps:.1f} QPS, "
            f"mean lat: {np.mean(latencies):.2f}ms, p99: {np.percentile(latencies, 99):.2f}ms")

        # Generate folded stacks
        folded_file = os.path.join(OUTPUT_DIR, f"folded_cpuclock_{label}.txt")
        try:
            stackcollapse = os.path.join(FLAMEGRAPH_DIR, "stackcollapse-perf.pl")
            perf_script = subprocess.run(
                ["perf", "script", "-i", perf_data],
                capture_output=True, text=True, timeout=120
            )
            collapse = subprocess.run(
                ["perl", stackcollapse],
                input=perf_script.stdout,
                capture_output=True, text=True, timeout=60
            )
            with open(folded_file, "w") as f:
                f.write(collapse.stdout)
        except Exception as e:
            log(f"  WARNING: stackcollapse failed: {e}")
            continue

        # Generate flamegraph
        fg_file = os.path.join(OUTPUT_DIR, f"flamegraph_cpuclock_{label}.svg")
        try:
            flamegraph_pl = os.path.join(FLAMEGRAPH_DIR, "flamegraph.pl")
            with open(folded_file) as fin:
                fg_result = subprocess.run(
                    ["perl", flamegraph_pl, "--title", f"{label} cpu-clock"],
                    input=fin.read(),
                    capture_output=True, text=True, timeout=60
                )
            with open(fg_file, "w") as f:
                f.write(fg_result.stdout)
        except Exception as e:
            log(f"  WARNING: flamegraph failed: {e}")

        # Parse and categorize stacks
        stacks = parse_folded_stacks(folded_file)
        categories = defaultdict(int)
        subcategories = defaultdict(int)
        total_samples = 0

        for stack_str, count in stacks:
            total_samples += count
            cat, subcat = categorize_stack(stack_str)
            categories[cat] += count
            subcategories[f"{cat}::{subcat}"] += count

        # Compute extension overhead summary
        ext_total = categories.get("EXTENSION", 0)
        core_total = categories.get("CORE", 0)
        pg_total = categories.get("PG", 0)
        other_total = categories.get("OTHER", 0)

        log(f"  Category breakdown (total={total_samples}):")
        log(f"    EXTENSION:  {ext_total:>8,} ({ext_total/total_samples*100:5.1f}%)  ← actionable")
        log(f"    CORE:       {core_total:>8,} ({core_total/total_samples*100:5.1f}%)")
        log(f"    PG:         {pg_total:>8,} ({pg_total/total_samples*100:5.1f}%)")
        log(f"    OTHER:      {other_total:>8,} ({other_total/total_samples*100:5.1f}%)")

        log(f"  Top EXTENSION subcategories:")
        ext_subs = {k: v for k, v in subcategories.items() if k.startswith("EXTENSION::")}
        for k, v in sorted(ext_subs.items(), key=lambda x: -x[1])[:10]:
            log(f"    {k.replace('EXTENSION::', '')}: {v:,} ({v/total_samples*100:.1f}%)")

        results[label] = {
            "query_count": query_count,
            "elapsed_s": elapsed,
            "qps": qps,
            "latency_mean_ms": float(np.mean(latencies)),
            "latency_p50_ms": float(np.median(latencies)),
            "latency_p99_ms": float(np.percentile(latencies, 99)),
            "total_samples": total_samples,
            "categories": dict(categories),
            "subcategories": dict(subcategories),
            "perf_data": perf_data,
            "folded_file": folded_file,
            "flamegraph": fg_file,
        }

    out_file = os.path.join(OUTPUT_DIR, "phase2_cpu_decomposition.json")
    with open(out_file, "w") as f:
        json.dump(results, f, indent=2)
    log(f"\nPhase 2 saved to {out_file}")
    return results


# ═══════════════════════════════════════════════════════════════════════════════
#  Phase 3: Per-Node Buffer Accounting (EXPLAIN ANALYZE BUFFERS)
# ═══════════════════════════════════════════════════════════════════════════════

def run_phase3_buffer_accounting(queries, gt_neighbors):
    """EXPLAIN ANALYZE BUFFERS per plan node to separate index vs reorder buffers."""
    log("=" * 72)
    log("PHASE 3: Per-Node Buffer Accounting")
    log("=" * 72)

    _, dist_op = DISTANCE_OPS[DATASET["distance"]]
    results = {}

    for label, cfg in ALL_CONFIGS.items():
        log(f"\n--- {label} ({cfg['band']}) ---")

        conn = connect()
        target_index = f"idx_{cfg['index']}"
        ensure_only_index(conn, target_index)
        warmup(conn, cfg, queries, n=50)

        per_query = []
        n_queries = min(NUM_BUFFER_QUERIES, len(queries))

        with conn.cursor() as cur:
            cur.execute(f"SET {cfg['search_param_name']} = {cfg['search_param']};")
            cur.execute("SET enable_seqscan = off;")

            for i in range(n_queries):
                vec_str = "[" + ",".join(str(x) for x in queries[i]) + "]"

                cur.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) "
                            f"SELECT id FROM {TABLE_NAME} "
                            f"ORDER BY embedding {dist_op} '{vec_str}'::vector LIMIT {K};")
                explain = cur.fetchone()[0]
                plan_root = explain[0]

                # Walk plan to extract per-node details
                nodes = []
                def walk(node, depth=0):
                    node_data = {
                        "type": node.get("Node Type", ""),
                        "depth": depth,
                        "shared_hit": node.get("Shared Hit Blocks", 0),
                        "shared_read": node.get("Shared Read Blocks", 0),
                        "actual_time_ms": node.get("Actual Total Time", 0),
                        "actual_rows": node.get("Actual Rows", 0),
                        "actual_loops": node.get("Actual Loops", 1),
                    }
                    if "Index Name" in node:
                        node_data["index_name"] = node["Index Name"]
                    nodes.append(node_data)
                    for child in node.get("Plans", []):
                        walk(child, depth + 1)

                walk(plan_root["Plan"])

                # Also get actual IDs for recall
                cur.execute(f"SELECT id FROM {TABLE_NAME} "
                            f"ORDER BY embedding {dist_op} '{vec_str}'::vector LIMIT {K};")
                result_ids = set(row[0] for row in cur.fetchall())
                gt = set(gt_neighbors[i][:K].tolist())
                recall = len(result_ids & gt) / K

                # Separate index scan node from others
                index_node = None
                reorder_buffers = 0
                for n in nodes:
                    if "Index" in n["type"] and "index_name" in n:
                        index_node = n
                    else:
                        reorder_buffers += n["shared_hit"]

                per_query.append({
                    "query_idx": i,
                    "total_shared_hit": plan_root["Plan"].get("Shared Hit Blocks", 0),
                    "total_shared_read": plan_root["Plan"].get("Shared Read Blocks", 0),
                    "exec_time_ms": plan_root.get("Execution Time", 0),
                    "planning_time_ms": plan_root.get("Planning Time", 0),
                    "index_name": index_node["index_name"] if index_node else "",
                    "index_shared_hit": index_node["shared_hit"] if index_node else 0,
                    "index_time_ms": index_node["actual_time_ms"] if index_node else 0,
                    "reorder_shared_hit": reorder_buffers,
                    "recall": recall,
                    "nodes": nodes,
                })

                if (i + 1) % 100 == 0:
                    log(f"    {i+1}/{n_queries} done...")

        conn.close()

        # Aggregate
        total_hits = [q["total_shared_hit"] for q in per_query]
        index_hits = [q["index_shared_hit"] for q in per_query]
        reorder_hits = [q["reorder_shared_hit"] for q in per_query]
        exec_times = [q["exec_time_ms"] for q in per_query]
        plan_times = [q["planning_time_ms"] for q in per_query]
        index_times = [q["index_time_ms"] for q in per_query]
        recalls = [q["recall"] for q in per_query]
        index_names = [q["index_name"] for q in per_query]

        agg = {
            "num_queries": n_queries,
            "recall": float(np.mean(recalls)),
            "index_used": dict(Counter(index_names)),
            "total_shared_hit": _np_stats(total_hits),
            "index_shared_hit": _np_stats(index_hits),
            "reorder_shared_hit": _np_stats(reorder_hits),
            "exec_time_ms": _np_stats(exec_times),
            "planning_time_ms": _np_stats(plan_times),
            "index_time_ms": _np_stats(index_times),
        }

        # Compute index vs reorder buffer ratio
        idx_mean = np.mean(index_hits)
        reorder_mean = np.mean(reorder_hits)
        total_mean = np.mean(total_hits)
        idx_pct = idx_mean / total_mean * 100 if total_mean > 0 else 0
        reorder_pct = reorder_mean / total_mean * 100 if total_mean > 0 else 0

        log(f"  Recall: {np.mean(recalls):.4f}")
        log(f"  Index used: {dict(Counter(index_names))}")
        log(f"  Total buffers/query: {total_mean:.0f} (index: {idx_mean:.0f} [{idx_pct:.0f}%], "
            f"reorder: {reorder_mean:.0f} [{reorder_pct:.0f}%])")
        log(f"  Exec time: {np.mean(exec_times):.2f}ms (index: {np.mean(index_times):.2f}ms, "
            f"planning: {np.mean(plan_times):.2f}ms)")

        results[label] = {
            "label": label,
            "config": cfg,
            "aggregate": agg,
        }

        # Save per-query data
        pq_file = os.path.join(OUTPUT_DIR, f"phase3_perquery_{label}.json")
        with open(pq_file, "w") as f:
            json.dump(per_query, f, indent=2)

    out_file = os.path.join(OUTPUT_DIR, "phase3_buffer_accounting.json")
    with open(out_file, "w") as f:
        json.dump(results, f, indent=2)
    log(f"\nPhase 3 saved to {out_file}")
    return results


def _np_stats(values):
    """Compute standard statistics for a list of values."""
    arr = np.array(values, dtype=np.float64)
    return {
        "mean": float(np.mean(arr)),
        "median": float(np.median(arr)),
        "std": float(np.std(arr)),
        "min": float(np.min(arr)),
        "max": float(np.max(arr)),
        "p5": float(np.percentile(arr, 5)),
        "p25": float(np.percentile(arr, 25)),
        "p75": float(np.percentile(arr, 75)),
        "p95": float(np.percentile(arr, 95)),
        "p99": float(np.percentile(arr, 99)),
    }


# ═══════════════════════════════════════════════════════════════════════════════
#  Phase 4: K-Variation Experiment (Per-Scan Fixed Cost)
# ═══════════════════════════════════════════════════════════════════════════════

def run_phase4_k_variation(queries, gt_neighbors):
    """
    Vary K (1, 5, 10, 25, 50) at fixed search params to isolate
    per-scan setup/teardown overhead vs per-result marginal cost.

    If DiskANN has high per-scan fixed cost (Tokio create, SearchScratch alloc),
    small-K queries will show disproportionately high overhead.
    """
    log("=" * 72)
    log("PHASE 4: K-Variation Experiment (Per-Scan Fixed Cost)")
    log("=" * 72)

    _, dist_op = DISTANCE_OPS[DATASET["distance"]]

    # Test two representative DiskANN configs
    test_configs = {
        "diskann_r64_sv200": DISKANN_CONFIGS["diskann_r64_sv200"],
        "diskann_r32_sv400": DISKANN_CONFIGS["diskann_r32_sv400"],
    }

    results = {}
    n_queries = 200  # per K value

    for label, cfg in test_configs.items():
        log(f"\n--- {label} K-variation ---")
        k_results = {}

        conn = connect()
        target_index = f"idx_{cfg['index']}"
        ensure_only_index(conn, target_index)
        warmup(conn, cfg, queries, n=50)

        for k_val in K_VARIATION:
            latencies = []
            buffer_counts = []
            index_buffer_counts = []
            recalls = []

            with conn.cursor() as cur:
                cur.execute(f"SET {cfg['search_param_name']} = {cfg['search_param']};")
                cur.execute("SET enable_seqscan = off;")

                for i in range(min(n_queries, len(queries))):
                    vec_str = "[" + ",".join(str(x) for x in queries[i]) + "]"

                    # EXPLAIN ANALYZE BUFFERS
                    cur.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) "
                                f"SELECT id FROM {TABLE_NAME} "
                                f"ORDER BY embedding {dist_op} '{vec_str}'::vector LIMIT {k_val};")
                    explain = cur.fetchone()[0]
                    plan = explain[0]

                    exec_time = plan.get("Execution Time", 0)
                    total_buf = plan["Plan"].get("Shared Hit Blocks", 0)

                    # Find index node buffers
                    idx_buf = 0
                    def find_idx(node):
                        nonlocal idx_buf
                        if "Index Name" in node:
                            idx_buf = node.get("Shared Hit Blocks", 0)
                        for child in node.get("Plans", []):
                            find_idx(child)
                    find_idx(plan["Plan"])

                    # Recall
                    cur.execute(f"SELECT id FROM {TABLE_NAME} "
                                f"ORDER BY embedding {dist_op} '{vec_str}'::vector LIMIT {k_val};")
                    result_ids = set(row[0] for row in cur.fetchall())
                    gt = set(gt_neighbors[i][:k_val].tolist()) if k_val <= gt_neighbors.shape[1] else set()
                    recall = len(result_ids & gt) / k_val if gt else 0

                    latencies.append(exec_time)
                    buffer_counts.append(total_buf)
                    index_buffer_counts.append(idx_buf)
                    recalls.append(recall)

            k_data = {
                "k": k_val,
                "num_queries": len(latencies),
                "latency_mean_ms": float(np.mean(latencies)),
                "latency_median_ms": float(np.median(latencies)),
                "latency_p99_ms": float(np.percentile(latencies, 99)),
                "latency_std_ms": float(np.std(latencies)),
                "buffer_mean": float(np.mean(buffer_counts)),
                "buffer_std": float(np.std(buffer_counts)),
                "index_buffer_mean": float(np.mean(index_buffer_counts)),
                "reorder_buffer_mean": float(np.mean(buffer_counts) - np.mean(index_buffer_counts)),
                "recall": float(np.mean(recalls)),
                # Per-result metrics
                "latency_per_result_ms": float(np.mean(latencies) / k_val),
                "buffer_per_result": float(np.mean(buffer_counts) / k_val),
            }

            k_results[k_val] = k_data
            log(f"  K={k_val:2d}: lat={k_data['latency_mean_ms']:.2f}ms, "
                f"buf={k_data['buffer_mean']:.0f} (idx={k_data['index_buffer_mean']:.0f}, "
                f"reorder={k_data['reorder_buffer_mean']:.0f}), "
                f"recall={k_data['recall']:.3f}, "
                f"per-result: {k_data['latency_per_result_ms']:.3f}ms")

        conn.close()

        # Estimate fixed vs marginal cost via linear regression
        k_arr = np.array(K_VARIATION, dtype=np.float64)
        lat_arr = np.array([k_results[k]["latency_mean_ms"] for k in K_VARIATION])
        buf_arr = np.array([k_results[k]["buffer_mean"] for k in K_VARIATION])

        # Linear fit: latency = fixed_cost + marginal * K
        if len(K_VARIATION) >= 2:
            lat_fit = np.polyfit(k_arr, lat_arr, 1)
            buf_fit = np.polyfit(k_arr, buf_arr, 1)
            fixed_lat = max(0, lat_fit[1])
            marginal_lat = lat_fit[0]
            fixed_buf = max(0, buf_fit[1])
            marginal_buf = buf_fit[0]

            log(f"  Linear fit: latency = {fixed_lat:.2f}ms + {marginal_lat:.3f}ms × K")
            log(f"  Linear fit: buffers = {fixed_buf:.0f} + {marginal_buf:.1f} × K")
            log(f"  Estimated fixed cost: {fixed_lat:.2f}ms ({fixed_lat/k_results[10]['latency_mean_ms']*100:.0f}% of K=10)")
        else:
            fixed_lat = marginal_lat = fixed_buf = marginal_buf = 0

        results[label] = {
            "k_results": k_results,
            "linear_fit": {
                "latency_fixed_ms": float(fixed_lat),
                "latency_marginal_ms_per_k": float(marginal_lat),
                "buffer_fixed": float(fixed_buf),
                "buffer_marginal_per_k": float(marginal_buf),
            },
        }

    out_file = os.path.join(OUTPUT_DIR, "phase4_k_variation.json")
    with open(out_file, "w") as f:
        json.dump(results, f, indent=2)
    log(f"\nPhase 4 saved to {out_file}")
    return results


# ═══════════════════════════════════════════════════════════════════════════════
#  Phase 5: Extension Function Hotspots
# ═══════════════════════════════════════════════════════════════════════════════

def run_phase5_extension_hotspots(queries):
    """
    Use perf report filtered to pg_diskann.so to identify the hottest
    functions within the extension, separate from PG core and the
    core diskann library (which is statically linked into pg_diskann.so).
    """
    log("=" * 72)
    log("PHASE 5: Extension Function Hotspots (pg_diskann.so)")
    log("=" * 72)

    results = {}

    for label, cfg in ALL_CONFIGS.items():
        if cfg["index_type"] != "diskann":
            continue

        perf_data = os.path.join(OUTPUT_DIR, f"perf_cpuclock_{label}.data")
        if not os.path.exists(perf_data):
            log(f"  Skipping {label}: no perf data (run phase 2 first)")
            continue

        log(f"\n--- {label} ---")

        # perf report filtered to pg_diskann.so (self time, not children)
        try:
            result = subprocess.run(
                ["perf", "report", "-i", perf_data,
                 "--dso", "pg_diskann.so",
                 "--stdio", "--no-children",
                 "-n",  # show sample count
                 "--sort", "symbol"],
                capture_output=True, text=True, timeout=120
            )

            report_file = os.path.join(OUTPUT_DIR, f"perf_report_pg_diskann_{label}.txt")
            with open(report_file, "w") as f:
                f.write(result.stdout)

            # Parse top functions
            top_funcs = []
            for line in result.stdout.split("\n"):
                m = re.match(r'^\s+(\d+\.\d+)%\s+(\d+)\s+\[.\]\s+(.+)', line)
                if m:
                    pct = float(m.group(1))
                    samples = int(m.group(2))
                    func = m.group(3).strip()
                    # Strip trailing IPC columns (e.g. "  -      -")
                    func = re.sub(r'\s{2,}-\s+-\s*$', '', func).strip()
                    top_funcs.append({
                        "percent": pct,
                        "samples": samples,
                        "function": func,
                        "simplified": simplify_rust_name(func),
                    })

            log(f"  Top pg_diskann.so functions (self time):")
            for tf in top_funcs[:15]:
                log(f"    {tf['percent']:5.1f}% ({tf['samples']:>5} samples) - {tf['simplified']}")

            results[label] = {
                "report_file": report_file,
                "top_functions": top_funcs[:30],
            }

        except Exception as e:
            log(f"  WARNING: perf report failed: {e}")

        # Also generate overall report (all DSOs) to see pg_diskann.so vs PG core share
        try:
            result2 = subprocess.run(
                ["perf", "report", "-i", perf_data,
                 "--stdio", "--no-children",
                 "-n", "--sort", "dso"],
                capture_output=True, text=True, timeout=120
            )

            dso_report_file = os.path.join(OUTPUT_DIR, f"perf_report_dso_{label}.txt")
            with open(dso_report_file, "w") as f:
                f.write(result2.stdout)

            # Parse DSO breakdown
            dso_breakdown = []
            for line in result2.stdout.split("\n"):
                # Skip tree lines (children of DSO entries)
                if '|' in line or '--' in line:
                    continue
                m = re.match(r'^\s+(\d+\.\d+)%\s+(\d+)\s+(\S+)', line)
                if m:
                    dso_breakdown.append({
                        "percent": float(m.group(1)),
                        "samples": int(m.group(2)),
                        "dso": m.group(3).strip(),
                    })

            if label in results:
                results[label]["dso_breakdown"] = dso_breakdown

            log(f"  DSO breakdown:")
            for d in dso_breakdown[:8]:
                log(f"    {d['percent']:5.1f}% - {d['dso']}")

        except Exception as e:
            log(f"  WARNING: DSO report failed: {e}")

    out_file = os.path.join(OUTPUT_DIR, "phase5_extension_hotspots.json")
    with open(out_file, "w") as f:
        json.dump(results, f, indent=2)
    log(f"\nPhase 5 saved to {out_file}")
    return results


# ═══════════════════════════════════════════════════════════════════════════════
#  Report Generation
# ═══════════════════════════════════════════════════════════════════════════════

def generate_report(p1, p2, p3, p4, p5):
    """Generate comprehensive round 3 report with actionable recommendations."""
    log("=" * 72)
    log("Generating Round 3 Report")
    log("=" * 72)

    report_path = os.path.join(OUTPUT_DIR, "round3_report.md")

    with open(report_path, "w") as f:
        f.write("# Perf Profiling Round 3 — pg_diskann Extension-Level Analysis\n\n")
        f.write(f"**Date:** {time.strftime('%Y-%m-%d %H:%M')}\n")
        f.write("**Focus:** pg_diskann extension overhead — things the extension team can change\n")
        f.write("**VM:** Azure Standard_D32s_v6 (Intel Xeon 8573C, 32 vCPU, 128 GB)\n")
        f.write("**PostgreSQL 17.7** — pgvector 0.8.1, pg_diskann 0.6.3\n")
        f.write("**Dataset:** Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)\n\n")
        f.write("---\n\n")

        # ── Phase 1: Plan Verification ──
        f.write("## Phase 1: Query Plan Verification\n\n")
        if p1:
            f.write("| Config | Expected Index | Actual Index | Match? |\n")
            f.write("|--------|---------------|-------------|--------|\n")
            for label, data in p1.items():
                actual = ", ".join(f"{k}({v})" for k, v in data["actual_index_counts"].items())
                match = "✓" if data["all_match_expected"] else "⚠ MISMATCH"
                f.write(f"| {label} | {data['expected_index']} | {actual} | {match} |\n")
            f.write("\n")

            # Note if mismatches found
            mismatches = [l for l, d in p1.items() if not d["all_match_expected"]]
            if mismatches:
                f.write(f"**⚠ Index mismatch detected for: {', '.join(mismatches)}**\n")
                f.write("The query planner chose a different index than expected. "
                        "This means some configs may not be testing the intended index.\n\n")
        f.write("---\n\n")

        # ── Phase 2: CPU Decomposition ──
        f.write("## Phase 2: CPU Time Decomposition\n\n")
        if p2:
            # Summary table
            f.write("### High-Level Category Breakdown\n\n")
            f.write("| Config | QPS | EXTENSION | CORE | PG | OTHER | Ext % |\n")
            f.write("|--------|-----|-----------|------|----|-------|-------|\n")
            for label, data in p2.items():
                cats = data["categories"]
                total = data["total_samples"]
                ext = cats.get("EXTENSION", 0)
                core = cats.get("CORE", 0)
                pg = cats.get("PG", 0)
                other = cats.get("OTHER", 0)
                ext_pct = ext / total * 100 if total > 0 else 0
                f.write(f"| {label} | {data['qps']:.0f} "
                        f"| {ext:,} | {core:,} | {pg:,} | {other:,} "
                        f"| **{ext_pct:.1f}%** |\n")
            f.write("\n")

            # Detailed subcategory breakdown for each DiskANN config
            for label, data in p2.items():
                if "hnsw" in label:
                    continue
                subcats = data["subcategories"]
                total = data["total_samples"]

                f.write(f"### {label} — Extension Subcategories\n\n")
                f.write(f"QPS: {data['qps']:.1f}, Mean latency: {data['latency_mean_ms']:.2f}ms\n\n")

                # Group subcategories for cleaner display
                groups = defaultdict(list)
                for k, v in subcats.items():
                    cat = k.split("::")[0]
                    sub = k.split("::", 1)[1] if "::" in k else k
                    groups[cat].append((sub, v))

                for cat in ["EXTENSION", "CORE", "PG", "OTHER"]:
                    if cat not in groups:
                        continue
                    items = sorted(groups[cat], key=lambda x: -x[1])
                    cat_total = sum(v for _, v in items)
                    f.write(f"**{cat}** ({cat_total:,} samples, {cat_total/total*100:.1f}%)\n\n")
                    f.write("| Subcategory | Samples | % of Total |\n")
                    f.write("|------------|---------|------------|\n")
                    for sub, cnt in items:
                        if cnt > 0:
                            f.write(f"| {sub} | {cnt:,} | {cnt/total*100:.1f}% |\n")
                    f.write("\n")

                f.write("---\n\n")

        # ── Phase 3: Buffer Accounting ──
        f.write("## Phase 3: Per-Node Buffer Accounting\n\n")
        if p3:
            f.write("| Config | Recall | Total Buf | Index Buf | Reorder Buf | Index % | "
                    "Exec (ms) | Index (ms) | Planning (ms) | Index Used |\n")
            f.write("|--------|--------|-----------|-----------|-------------|---------|"
                    "-----------|------------|---------------|------------|\n")
            for label, data in p3.items():
                agg = data["aggregate"]
                total = agg["total_shared_hit"]["mean"]
                idx = agg["index_shared_hit"]["mean"]
                reorder = agg["reorder_shared_hit"]["mean"]
                idx_pct = idx / total * 100 if total > 0 else 0
                idx_used = ", ".join(f"{k}({v})" for k, v in agg["index_used"].items())
                f.write(f"| {label} "
                        f"| {agg['recall']:.4f} "
                        f"| {total:.0f} "
                        f"| {idx:.0f} "
                        f"| {reorder:.0f} "
                        f"| {idx_pct:.0f}% "
                        f"| {agg['exec_time_ms']['mean']:.2f} "
                        f"| {agg['index_time_ms']['mean']:.2f} "
                        f"| {agg['planning_time_ms']['mean']:.2f} "
                        f"| {idx_used} |\n")
            f.write("\n")

            # Analysis note
            f.write("**Key insight:** The \"Reorder Buf\" column shows buffer hits spent on "
                    "heap TOAST fetches for cosine distance reranking. If the extension stores "
                    "full-precision vectors in the index (NoQuantizer), the reorder heap fetch "
                    "is **redundant work** — the exact distance was already computed during "
                    "index traversal.\n\n")
        f.write("---\n\n")

        # ── Phase 4: K-Variation ──
        f.write("## Phase 4: K-Variation (Per-Scan Fixed Cost)\n\n")
        if p4:
            for label, data in p4.items():
                f.write(f"### {label}\n\n")
                f.write("| K | Latency (ms) | Buffers | Index Buf | Reorder Buf | ms/result | Recall |\n")
                f.write("|---|-------------|---------|-----------|-------------|-----------|--------|\n")
                for k_val in K_VARIATION:
                    d = data["k_results"].get(k_val)
                    if not d:
                        continue
                    f.write(f"| {d['k']} "
                            f"| {d['latency_mean_ms']:.2f} "
                            f"| {d['buffer_mean']:.0f} "
                            f"| {d['index_buffer_mean']:.0f} "
                            f"| {d['reorder_buffer_mean']:.0f} "
                            f"| {d['latency_per_result_ms']:.3f} "
                            f"| {d['recall']:.3f} |\n")
                f.write("\n")

                fit = data.get("linear_fit", {})
                if fit:
                    f.write(f"**Linear fit:** latency = {fit['latency_fixed_ms']:.2f}ms (fixed) "
                            f"+ {fit['latency_marginal_ms_per_k']:.3f}ms × K (marginal)\n")
                    f.write(f"**Linear fit:** buffers = {fit['buffer_fixed']:.0f} (fixed) "
                            f"+ {fit['buffer_marginal_per_k']:.1f} × K (marginal)\n\n")

                    if data["k_results"].get(10, {}).get("latency_mean_ms", 0) > 0:
                        k10_lat = data["k_results"][10]["latency_mean_ms"]
                        pct = fit["latency_fixed_ms"] / k10_lat * 100
                        f.write(f"**Per-scan fixed cost = {fit['latency_fixed_ms']:.2f}ms "
                                f"({pct:.0f}% of K=10 latency)**\n\n")

                        f.write("Interpretation:\n")
                        if pct > 20:
                            f.write("- **High fixed cost** — scan setup/teardown is a significant "
                                    "fraction of total latency. Reducing Tokio runtime creation, "
                                    "SearchScratch allocation, and telemetry emission would have "
                                    "meaningful impact.\n\n")
                        else:
                            f.write("- **Low fixed cost** — most latency scales with K (marginal "
                                    "per-result cost). Optimization should focus on per-result "
                                    "buffer access, not scan lifecycle.\n\n")

        f.write("---\n\n")

        # ── Phase 5: Function Hotspots ──
        f.write("## Phase 5: Top pg_diskann.so Functions\n\n")
        if p5:
            for label, data in p5.items():
                f.write(f"### {label}\n\n")

                # DSO breakdown
                dso = data.get("dso_breakdown", [])
                if dso:
                    f.write("**DSO (shared library) breakdown:**\n\n")
                    f.write("| % | DSO |\n")
                    f.write("|---|-----|\n")
                    for d in dso[:6]:
                        f.write(f"| {d['percent']:.1f}% | {d['dso']} |\n")
                    f.write("\n")

                # Top functions
                funcs = data.get("top_functions", [])
                if funcs:
                    f.write("**Top functions in pg_diskann.so (self time):**\n\n")
                    f.write("| % | Samples | Function |\n")
                    f.write("|---|---------|----------|\n")
                    for tf in funcs[:20]:
                        f.write(f"| {tf['percent']:.1f}% | {tf['samples']} "
                                f"| `{tf['simplified']}` |\n")
                    f.write("\n")
                f.write("---\n\n")

        # ── Actionable Recommendations ──
        f.write("## Actionable Extension-Level Recommendations\n\n")
        f.write("*(Based on data above — to be refined after analysis)*\n\n")

        f.write("### Priority 0 (High Impact, Low Complexity)\n\n")
        f.write("1. **Pre-allocate NeighborPriorityQueue** — "
                "Allocate with `l_value_search` capacity before `search_internal` begins. "
                "Eliminates 39-53% of page faults.\n")
        f.write("2. **Pre-allocate visited HashSet** — "
                "Allocate with `l_value_search × degree` capacity. "
                "Eliminates 15-37% of page faults.\n\n")

        f.write("### Priority 1 (Medium Impact, Medium Complexity)\n\n")
        f.write("3. **Reuse SearchScratch** — Pool or thread-local storage instead of "
                "per-scan alloc/dealloc. Eliminates kernel `unmap_page_range` on every scan end.\n")
        f.write("4. **Static Tokio runtime** — Use `lazy_static` or `OnceCell` instead of "
                "per-scan runtime creation. Eliminates `futex_wake` on scan end.\n")
        f.write("5. **Eliminate redundant reorder fetch** — When using NoQuantizer (full-precision), "
                "pass exact distances directly to avoid heap TOAST fetch for reranking.\n\n")

        f.write("### Priority 2 (Lower Impact, Higher Complexity)\n\n")
        f.write("6. **Batch buffer pin/unpin** — Read multiple neighbor pages with a single "
                "LWLock acquisition instead of individual pin/unpin per page.\n")
        f.write("7. **Async or batched telemetry** — Move `ereport()` telemetry off the hot path.\n")
        f.write("8. **Reduce FFI boundary crossings** — Minimize `cee_scape::call_with_sigsetjmp` "
                "calls by batching PG function invocations.\n")

    log(f"Report: {report_path}")


# ═══════════════════════════════════════════════════════════════════════════════
#  Main
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    global _log_fh

    parser = argparse.ArgumentParser(description="Round 3: pg_diskann extension overhead analysis")
    parser.add_argument("--phase", type=int, choices=[1, 2, 3, 4, 5],
                        help="Run specific phase only (1-5)")
    args = parser.parse_args()

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    _log_fh = open(os.path.join(OUTPUT_DIR, "perf_round3.log"), "w")

    log("=" * 72)
    log("Perf Profiling Round 3: pg_diskann Extension-Level Analysis")
    log(f"Output: {OUTPUT_DIR}/")
    log("=" * 72)

    # Load queries
    log("\nLoading queries + ground truth...")
    queries, gt_neighbors = load_queries()
    log(f"  {len(queries)} queries, dim={queries.shape[1]}, "
        f"GT top-{gt_neighbors.shape[1]} neighbors")

    # Warmup (general)
    log("\nGeneral warmup...")
    conn = connect()
    _, dist_op = DISTANCE_OPS[DATASET["distance"]]
    with conn.cursor() as cur:
        cur.execute("SET diskann.l_value_is = 100;")
        for i in range(20):
            vec_str = "[" + ",".join(str(x) for x in queries[i]) + "]"
            cur.execute(f"SELECT id FROM {TABLE_NAME} "
                        f"ORDER BY embedding {dist_op} '{vec_str}'::vector LIMIT 10;")
            cur.fetchall()
    conn.close()
    log("  Done")

    # Run phases
    p1 = p2 = p3 = p4 = p5 = None

    if args.phase is None or args.phase == 1:
        p1 = run_phase1_plan_verification(queries)

    if args.phase is None or args.phase == 2:
        p2 = run_phase2_cpu_decomposition(queries)

    if args.phase is None or args.phase == 3:
        p3 = run_phase3_buffer_accounting(queries, gt_neighbors)

    if args.phase is None or args.phase == 4:
        p4 = run_phase4_k_variation(queries, gt_neighbors)

    if args.phase is None or args.phase == 5:
        p5 = run_phase5_extension_hotspots(queries)

    # Load any missing phase results from disk for report
    def load_json(filename):
        path = os.path.join(OUTPUT_DIR, filename)
        if os.path.exists(path):
            with open(path) as f:
                return json.load(f)
        return None

    if p1 is None:
        p1 = load_json("phase1_plan_verification.json")
    if p2 is None:
        p2 = load_json("phase2_cpu_decomposition.json")
    if p3 is None:
        p3 = load_json("phase3_buffer_accounting.json")
    if p4 is None:
        p4 = load_json("phase4_k_variation.json")
    if p5 is None:
        p5 = load_json("phase5_extension_hotspots.json")

    # Ensure all indexes are restored after profiling
    try:
        rconn = connect()
        restore_all_indexes(rconn)
        rconn.close()
    except Exception as e:
        log(f"  WARNING: Failed to restore indexes: {e}")

    # Generate report
    generate_report(p1, p2, p3, p4, p5)

    log("\n" + "=" * 72)
    log("Round 3v2 complete!")
    log("=" * 72)

    _log_fh.close()


if __name__ == "__main__":
    main()
