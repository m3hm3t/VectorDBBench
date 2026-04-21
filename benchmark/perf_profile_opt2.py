#!/usr/bin/env python3
"""
Flamegraph profiling for pg_diskann mehmet/perf_opt_2 branch.
Profiles DiskANN r32 at sv75 and sv200, plus HNSW m32 at ef100.
Generates: perf data, folded stacks, flamegraphs (SVG), perf report text.
"""
import os, sys, time, signal, subprocess, json
import numpy as np
import psycopg2
import pyarrow.parquet as pq

# ─── Config ──────────────────────────────────────────────────────────────

TABLE = "bench_cohere_medium_1m"
DIST_OP = "<=>"
OUTPUT = "results_perf_opt_2"
FLAMEGRAPH_DIR = os.path.expanduser("~/FlameGraph")
DATA_DIR = "data"
PERF_FREQ = 999
PERF_DURATION = 30  # seconds
WARMUP_N = 200
K = 10

PG = dict(host="/tmp", port=5432, user="postgres", dbname="vectordb")

CONFIGS = {
    "diskann_r32_sv75": {
        "search_param_name": "diskann.l_value_is",
        "search_param": 75,
        "index_name": "idx_bench_cohere_medium_1m_diskann_r32",
    },
    "diskann_r32_sv200": {
        "search_param_name": "diskann.l_value_is",
        "search_param": 200,
        "index_name": "idx_bench_cohere_medium_1m_diskann_r32",
    },
}


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def connect():
    return psycopg2.connect(**PG)


def load_queries():
    test_path = os.path.join(DATA_DIR, "cohere_medium_1m", "test.parquet")
    if not os.path.exists(test_path):
        test_path = os.path.join(DATA_DIR, "test.parquet")
    t = pq.read_table(test_path)
    return np.array(t["emb"].to_pylist(), dtype=np.float32)


def ensure_index(conn, index_name):
    """Build the HNSW index if it doesn't exist."""
    with conn.cursor() as cur:
        cur.execute(f"SELECT 1 FROM pg_indexes WHERE indexname = '{index_name}'")
        if cur.fetchone():
            log(f"  Index {index_name} exists")
            return
    # Build HNSW if missing
    if "hnsw" in index_name:
        log(f"  Building {index_name} ...")
        with conn.cursor() as cur:
            conn.autocommit = True
            cur.execute(
                f"CREATE INDEX {index_name} ON {TABLE} "
                f"USING hnsw (embedding vector_cosine_ops) WITH (m = 32, ef_construction = 256)"
            )
            conn.autocommit = False
        log(f"  Built {index_name}")
    elif "diskann" in index_name:
        r = 32 if "r32" in index_name else 64
        log(f"  Building {index_name} (r={r}) ...")
        with conn.cursor() as cur:
            conn.autocommit = True
            cur.execute(
                f"CREATE INDEX {index_name} ON {TABLE} "
                f"USING diskann (embedding vector_cosine_ops) WITH (max_neighbors = {r})"
            )
            conn.autocommit = False
        log(f"  Built {index_name}")


def warmup(conn, cfg, queries, n=None):
    n = n or WARMUP_N
    with conn.cursor() as cur:
        cur.execute(f"SET {cfg['search_param_name']} = {cfg['search_param']};")
        cur.execute("SET enable_seqscan = off;")
        for i in range(min(n, len(queries))):
            v = "[" + ",".join(str(x) for x in queries[i]) + "]"
            cur.execute(f"SELECT id FROM {TABLE} ORDER BY embedding {DIST_OP} '{v}'::vector LIMIT {K};")
            cur.fetchall()


def profile_config(label, cfg, queries):
    log(f"\n{'='*60}")
    log(f"  Profiling: {label}")
    log(f"{'='*60}")

    conn = connect()
    ensure_index(conn, cfg["index_name"])

    # Get backend PID
    with conn.cursor() as cur:
        cur.execute("SELECT pg_backend_pid();")
        pid = cur.fetchone()[0]
    log(f"  Backend PID: {pid}")

    # Warmup
    warmup(conn, cfg, queries)
    log(f"  Warmup done ({WARMUP_N} queries)")

    # Start perf record
    perf_data = os.path.join(OUTPUT, f"perf_{label}.data")
    perf_cmd = ["perf", "record", "-e", "cpu-clock", "-g", "-F", str(PERF_FREQ),
                "-p", str(pid), "-o", perf_data]
    log(f"  perf record @ {PERF_FREQ}Hz for {PERF_DURATION}s ...")
    perf_proc = subprocess.Popen(perf_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    time.sleep(1)

    # Run queries
    query_count = 0
    latencies = []
    t_start = time.time()
    with conn.cursor() as cur:
        cur.execute(f"SET {cfg['search_param_name']} = {cfg['search_param']};")
        cur.execute("SET enable_seqscan = off;")
        while time.time() - t_start < PERF_DURATION:
            qi = query_count % len(queries)
            v = "[" + ",".join(str(x) for x in queries[qi]) + "]"
            t0 = time.time()
            cur.execute(f"SELECT id FROM {TABLE} ORDER BY embedding {DIST_OP} '{v}'::vector LIMIT {K};")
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
    lat_mean = np.mean(latencies)
    lat_p50 = np.median(latencies)
    lat_p99 = np.percentile(latencies, 99)
    log(f"  {query_count} queries in {elapsed:.1f}s = {qps:.1f} QPS")
    log(f"  Latency: mean={lat_mean:.2f}ms  P50={lat_p50:.2f}ms  P99={lat_p99:.2f}ms")

    # Generate folded stacks
    folded = os.path.join(OUTPUT, f"folded_{label}.txt")
    stackcollapse = os.path.join(FLAMEGRAPH_DIR, "stackcollapse-perf.pl")
    try:
        ps = subprocess.run(["perf", "script", "-i", perf_data],
                           capture_output=True, text=True, timeout=120)
        sc = subprocess.run(["perl", stackcollapse], input=ps.stdout,
                           capture_output=True, text=True, timeout=60)
        with open(folded, "w") as f:
            f.write(sc.stdout)
        log(f"  Folded stacks: {folded}")
    except Exception as e:
        log(f"  WARNING: stackcollapse failed: {e}")
        return None

    # Filter [unknown] frames from folded stacks for cleaner flamegraph
    folded_clean = os.path.join(OUTPUT, f"folded_clean_{label}.txt")
    try:
        with open(folded) as fin:
            clean_lines = []
            for line in fin:
                # Remove [unknown] frames from stack traces
                if not line.strip():
                    continue
                parts = line.rsplit(" ", 1)
                if len(parts) == 2:
                    stack, count = parts[0], parts[1].strip()
                    # Filter out frames containing [unknown]
                    frames = stack.split(";")
                    frames = [f for f in frames if "[unknown]" not in f]
                    if frames:
                        clean_lines.append(";".join(frames) + " " + count)
                else:
                    clean_lines.append(line.rstrip())
            with open(folded_clean, "w") as fout:
                fout.write("\n".join(clean_lines) + "\n")
        log(f"  Cleaned folded stacks: {folded_clean}")
    except Exception as e:
        log(f"  WARNING: folded stack cleaning failed: {e}")
        folded_clean = folded  # fall back to unfiltered

    # Generate flamegraph SVG (from cleaned stacks)
    fg_svg = os.path.join(OUTPUT, f"flamegraph_{label}.svg")
    flamegraph_pl = os.path.join(FLAMEGRAPH_DIR, "flamegraph.pl")
    try:
        with open(folded_clean) as fin:
            fg = subprocess.run(
                ["perl", flamegraph_pl, "--title", f"{label} (perf_opt_2) cpu-clock",
                 "--width", "1800"],
                input=fin.read(), capture_output=True, text=True, timeout=60)
        with open(fg_svg, "w") as f:
            f.write(fg.stdout)
        log(f"  Flamegraph: {fg_svg}")
    except Exception as e:
        log(f"  WARNING: flamegraph failed: {e}")

    # Generate DSO-sorted report (overall view, self time, with call trees)
    dso_report = os.path.join(OUTPUT, f"perf_report_dso_{label}.txt")
    try:
        rpt = subprocess.run(
            ["perf", "report", "-i", perf_data, "--stdio", "--no-children",
             "-n", "--sort", "dso"],
            capture_output=True, text=True, timeout=120)
        with open(dso_report, "w") as f:
            f.write(rpt.stdout)
        log(f"  DSO report: {dso_report}")
    except Exception as e:
        log(f"  WARNING: DSO report failed: {e}")

    # Generate pg_diskann.so-filtered report (extension function hotspots)
    ext_report = os.path.join(OUTPUT, f"perf_report_pg_diskann_{label}.txt")
    try:
        rpt2 = subprocess.run(
            ["perf", "report", "-i", perf_data,
             "--dso", "pg_diskann.so",
             "--stdio", "--no-children",
             "-n", "--sort", "symbol"],
            capture_output=True, text=True, timeout=120)
        with open(ext_report, "w") as f:
            f.write(rpt2.stdout)
        log(f"  Extension report: {ext_report}")
    except Exception as e:
        log(f"  WARNING: Extension report failed: {e}")

    # Generate annotated assembly for pg_diskann.so
    annotate_file = os.path.join(OUTPUT, f"perf_annotate_{label}.txt")
    try:
        ann = subprocess.run(
            ["perf", "annotate", "-i", perf_data, "--stdio",
             "--dsos", "pg_diskann.so", "--percent-limit", "0.5"],
            capture_output=True, text=True, timeout=120)
        with open(annotate_file, "w") as f:
            f.write(ann.stdout)
        log(f"  Annotated: {annotate_file}")
    except Exception as e:
        log(f"  WARNING: perf annotate failed: {e}")

    return {
        "label": label,
        "qps": qps,
        "query_count": query_count,
        "elapsed_s": elapsed,
        "latency_mean_ms": lat_mean,
        "latency_p50_ms": lat_p50,
        "latency_p99_ms": lat_p99,
        "perf_data": perf_data,
        "folded": folded,
        "folded_clean": folded_clean,
        "flamegraph": fg_svg,
        "dso_report": dso_report,
        "ext_report": ext_report,
        "annotate": annotate_file,
    }


def main():
    os.makedirs(OUTPUT, exist_ok=True)

    log("Loading queries...")
    queries = load_queries()
    log(f"  {len(queries)} queries, dim={queries.shape[1]}")

    results = {}
    for label, cfg in CONFIGS.items():
        r = profile_config(label, cfg, queries)
        if r:
            results[label] = r

    # Save summary
    summary_file = os.path.join(OUTPUT, "profiling_summary.json")
    with open(summary_file, "w") as f:
        json.dump(results, f, indent=2, default=str)
    log(f"\nSummary: {summary_file}")

    # Print summary table
    log("\n" + "=" * 70)
    log("  PROFILING SUMMARY (mehmet/perf_opt_2)")
    log("=" * 70)
    for label, r in results.items():
        log(f"  {label:30s}  QPS={r['qps']:>7.1f}  P50={r['latency_p50_ms']:>7.2f}ms  P99={r['latency_p99_ms']:>7.2f}ms")
    log("=" * 70)
    log("Done!")


if __name__ == "__main__":
    main()
