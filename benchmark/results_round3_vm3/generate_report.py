#!/usr/bin/env python3
"""Generate Round 3 VM3 report from benchmark_results.json."""
import json

with open("/root/VectorDBBench/benchmark/results_round3_vm3/benchmark_results.json") as f:
    data = json.load(f)

# Also load Round 3 (original VM) results for comparison
R3_RESULTS = {
    "hnsw_m32": {
        10:  {"qps": 1048, "recall": 0.8945, "p50": 0.92, "p95": 1.34, "p99": 1.57, "p999": 1.80},
        20:  {"qps": 775,  "recall": 0.9465, "p50": 1.27, "p95": 1.80, "p99": 2.20, "p999": 2.54},
        40:  {"qps": 505,  "recall": 0.9781, "p50": 1.97, "p95": 2.71, "p99": 2.98, "p999": 3.34},
        64:  {"qps": 359,  "recall": 0.9866, "p50": 2.79, "p95": 3.78, "p99": 4.01, "p999": 4.33},
        100: {"qps": 250,  "recall": 0.9918, "p50": 4.02, "p95": 5.41, "p99": 5.70, "p999": 6.01},
        128: {"qps": 203,  "recall": 0.9946, "p50": 4.97, "p95": 6.62, "p99": 7.00, "p999": 7.34},
        200: {"qps": 138,  "recall": 0.9971, "p50": 7.30, "p95": 9.71, "p99": 10.24, "p999": 10.72},
        256: {"qps": 110,  "recall": 0.9980, "p50": 9.18, "p95": 12.16, "p99": 12.85, "p999": 13.26},
        400: {"qps": 76,   "recall": 0.9985, "p50": 13.46, "p95": 17.52, "p99": 18.42, "p999": 19.27},
        512: {"qps": 60,   "recall": 0.9991, "p50": 16.94, "p95": 21.94, "p99": 23.17, "p999": 23.89},
    },
    "diskann_r32": {
        10:  {"qps": 851,  "recall": 0.8945}, 20:  {"qps": 677,  "recall": 0.9299},
        30:  {"qps": 563,  "recall": 0.9500}, 50:  {"qps": 437,  "recall": 0.9695},
        75:  {"qps": 330,  "recall": 0.9770}, 100: {"qps": 266,  "recall": 0.9824},
        150: {"qps": 191,  "recall": 0.9889}, 200: {"qps": 148,  "recall": 0.9912},
        300: {"qps": 96,   "recall": 0.9943}, 400: {"qps": 70,   "recall": 0.9950},
    },
    "diskann_r64": {
        10:  {"qps": 563,  "recall": 0.9436}, 20:  {"qps": 436,  "recall": 0.9681},
        30:  {"qps": 353,  "recall": 0.9810}, 50:  {"qps": 259,  "recall": 0.9888},
        75:  {"qps": 194,  "recall": 0.9921}, 100: {"qps": 152,  "recall": 0.9931},
        150: {"qps": 102,  "recall": 0.9964}, 200: {"qps": 74,   "recall": 0.9971},
        300: {"qps": 47,   "recall": 0.9985}, 400: {"qps": 33,   "recall": 0.9988},
    },
}

R3_BUILD = {
    "hnsw_m32":   {"time": 268, "size": "3.8 GB"},
    "diskann_r32": {"time": 291, "size": "4.0 GB"},
    "diskann_r64": {"time": 457, "size": "4.2 GB"},
}

lines = []
def w(s=""): lines.append(s)

w("# Benchmark Report — Round 3 VM3 (D32s_v6-3 Tuned PG Config)")
w()
w("## Dataset")
w()
w("| Property | Value |")
w("|----------|-------|")
w(f"| Name | {data['config']['dataset']} |")
w(f"| Vectors | {data['config']['num_vectors']:,} |")
w(f"| Dimensions | {data['config']['dim']} |")
w(f"| Queries | {data['config']['num_queries']:,} |")
w(f"| Distance | {data['config']['distance_metric']} |")
w(f"| K | {data['config']['k']} |")
w(f"| Runs/point | {data['config']['num_runs']} |")
w(f"| Warmup | {data['config']['warmup_queries']:,} |")
w()

w("## VM")
w()
w("| Property | Value |")
w("|----------|-------|")
w("| Host | pg-diskann-vm-d32v6-3 (20.110.215.208) |")
w("| SKU | Standard_D32s_v6 |")
w("| vCPU | 32 |")
w("| RAM | 128 GB |")
w("| Disk | 123 GB (root partition) |")
w("| PG | 17.7 (pgenv) |")
w("| pgvector | 0.8.1 |")
w("| pg_diskann | 0.6.3 |")
w()

w("## PG Tuning (Same as Round 3)")
w()
w("| Parameter | Value |")
w("|-----------|-------|")
for k, v in data["config"]["pg_tune"].items():
    w(f"| {k} | {v} |")
w("| huge_pages | on (18,000 x 2 MB = 36 GB) |")
w()

# Build times
w("## Index Configurations")
w()
w("| Name | Type | Build Params | Size | Build Time | vs R3-VM1 |")
w("|------|------|-------------|------|------------|-----------|")
for name, idx in data["indexes"].items():
    bp = idx["build_params"]
    if idx["index_type"] == "hnsw":
        params = f"m={bp['m']}, ef_construction={bp['ef_construction']}"
    else:
        params = f"max_neighbors={bp['max_neighbors']}, l_value_ib={bp['l_value_ib']}"
    size_gb = idx["index_size_mb"] / 1024
    r3_time = R3_BUILD[name]["time"]
    delta = (idx["build_time_s"] - r3_time) / r3_time * 100
    sign = "+" if delta > 0 else ""
    w(f"| {name} | {idx['index_type']} | {params} | {size_gb:.1f} GB | {idx['build_time_s']:.0f}s | {sign}{delta:.0f}% (was {r3_time}s) |")
w()

# Serial results table
w("## Results (Serial, C=1)")
w()
w("| Algorithm | Search Param | QPS | Recall@10 | P50 ms | P95 ms | P99 ms | P99.9 ms |")
w("|-----------|-------------|-----|-----------|--------|--------|--------|----------|")
for name, idx in data["indexes"].items():
    for sr in idx["search_results"]:
        sv = sr["search_param_value"]
        m = sr["median"]
        w(f"| {name} | {sv} | {m['qps']:.0f} | {m['recall']:.4f} | {m['p50_ms']:.2f} | {m['p95_ms']:.2f} | {m['p99_ms']:.2f} | {m['p999_ms']:.2f} |")
w()

# Comparison with Round 3 (original VM)
w("## VM3 vs VM1 (Round 3) QPS Comparison")
w()
w("| Algorithm | Param | VM1 QPS | VM3 QPS | Change |")
w("|-----------|-------|---------|---------|--------|")
for name, idx in data["indexes"].items():
    r3 = R3_RESULTS.get(name, {})
    for sr in idx["search_results"]:
        sv = sr["search_param_value"]
        vm3_qps = sr["median"]["qps"]
        if sv in r3:
            vm1_qps = r3[sv]["qps"]
            delta = (vm3_qps - vm1_qps) / vm1_qps * 100
            sign = "+" if delta > 0 else ""
            w(f"| {name} | {sv} | {vm1_qps} | {vm3_qps:.0f} | **{sign}{delta:.0f}%** |")
w()

# Recall comparison
w("## Recall Comparison (VM3 vs VM1)")
w()
w("| Algorithm | Param | VM1 R@10 | VM3 R@10 | Match? |")
w("|-----------|-------|----------|----------|--------|")
for name, idx in data["indexes"].items():
    r3 = R3_RESULTS.get(name, {})
    for sr in idx["search_results"]:
        sv = sr["search_param_value"]
        vm3_recall = sr["median"]["recall"]
        if sv in r3:
            vm1_recall = r3[sv]["recall"]
            diff = abs(vm3_recall - vm1_recall)
            match = "✓" if diff < 0.005 else f"Δ={diff:.4f}"
            w(f"| {name} | {sv} | {vm1_recall:.4f} | {vm3_recall:.4f} | {match} |")
w()

# Concurrent results
w("## Concurrent Results (Selected)")
w()
w("| Algorithm | Search Param | C | QPS | Recall@10 | P50 ms | P99 ms | Queries |")
w("|-----------|-------------|---|-----|-----------|--------|--------|---------|")
for name, idx in data["indexes"].items():
    for cr in idx.get("concurrent_results", []):
        sv = cr["search_param_value"]
        conc = cr["concurrency"]
        for c_key in sorted(conc.keys(), key=lambda x: int(x)):
            cl = conc[c_key]
            c = cl["concurrency"]
            w(f"| {name} | {sv} | {c} | {cl['qps']:,.0f} | {cl['recall']:.4f} | {cl['p50_ms']:.2f} | {cl['p99_ms']:.2f} | {cl['total_queries']:,} |")
w()

# Build summary
w("## Build Summary")
w()
w("| Index | VM1 Build (s) | VM3 Build (s) | VM1 Size | VM3 Size |")
w("|-------|--------------|--------------|----------|----------|")
for name, idx in data["indexes"].items():
    r3b = R3_BUILD[name]
    w(f"| {name} | {r3b['time']}s | {idx['build_time_s']:.0f}s | {r3b['size']} | {idx['index_size_mb']/1024:.1f} GB |")
w()

report = "\n".join(lines)
with open("/root/VectorDBBench/benchmark/report_round3/report_round3/00_config_summary_vm3.md", "w") as f:
    f.write(report)
print(report[:3000])
print("\n...\n")
print(f"Report written: {len(lines)} lines")
