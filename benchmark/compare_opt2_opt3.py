#!/usr/bin/env python3
"""Extract comparison data from perf_opt_2 vs perf_opt_3 benchmarks."""
import json, os

BASE = os.path.dirname(os.path.abspath(__file__))

def load(path):
    with open(os.path.join(BASE, path)) as f:
        return json.load(f)

def median(vals):
    s = sorted(vals)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m-1] + s[m]) / 2

def extract(data, idx):
    serial = []
    for sr in data["indexes"][idx]["search_results"]:
        runs = sr["runs"]
        serial.append({
            "sv": sr["search_param_value"],
            "recall": median([r["recall"] for r in runs]),
            "qps": median(sorted(r["qps"] for r in runs)),
            "p50": median([r["p50_ms"] for r in runs]),
            "p95": median([r["p95_ms"] for r in runs]),
            "p99": median([r["p99_ms"] for r in runs]),
            "p999": median([r["p999_ms"] for r in runs]),
        })
    conc = []
    for cr in data["indexes"][idx]["concurrent_results"]:
        e = cr.get("concurrency", {}).get("32")
        if e:
            conc.append({"sv": cr["search_param_value"], "qps": e["qps"],
                         "recall": e["recall"], "p50": e["p50_ms"], "p99": e["p99_ms"]})
    return serial, conc

opt2 = load("results_perf_opt_2/cohere_medium_1m/benchmark_results.json")
opt3 = load("results_perf_opt_3/cohere_medium_1m/benchmark_results.json")
base = load("results_main_baseline_v2/cohere_medium_1m/benchmark_results.json")

s2, c2 = extract(opt2, "diskann_r32")
s3, c3 = extract(opt3, "diskann_r32")
sb, cb = extract(base, "diskann_r32")

bt2 = opt2["indexes"]["diskann_r32"]["build_time_s"]
bt3 = opt3["indexes"]["diskann_r32"]["build_time_s"]
btb = base["indexes"]["diskann_r32"]["build_time_s"]
sz2 = opt2["indexes"]["diskann_r32"]["index_size_bytes"]
sz3 = opt3["indexes"]["diskann_r32"]["index_size_bytes"]
szb = base["indexes"]["diskann_r32"]["index_size_bytes"]

print("=== BUILD ===")
print(f"  baseline:   build={btb:.1f}s  size={szb/1e9:.2f} GB")
print(f"  perf_opt_2: build={bt2:.1f}s  size={sz2/1e9:.2f} GB")
print(f"  perf_opt_3: build={bt3:.1f}s  size={sz3/1e9:.2f} GB")
print(f"  opt3 vs opt2 build: {(bt3-bt2)/bt2*100:+.1f}%")
print(f"  opt3 vs baseline build: {(bt3-btb)/btb*100:+.1f}%")

print()
print("=== SERIAL QPS ===")
hdr = f"{'SV':>4} {'R(opt2)':>8} {'R(opt3)':>8} {'Base QPS':>10} {'Opt2 QPS':>10} {'Opt3 QPS':>10} {'Opt3vsBase':>11} {'Opt3vsOpt2':>11}"
print(hdr)
for a, b, c in zip(sb, s2, s3):
    sv = a["sv"]
    pct_base = (c["qps"] - a["qps"])/a["qps"]*100
    pct_opt2 = (c["qps"] - b["qps"])/b["qps"]*100
    print(f"{sv:>4} {b['recall']:>8.4f} {c['recall']:>8.4f} {a['qps']:>10.1f} {b['qps']:>10.1f} {c['qps']:>10.1f} {pct_base:>+10.1f}% {pct_opt2:>+10.1f}%")

print()
print("=== SERIAL P99 LATENCY (ms) ===")
hdr2 = f"{'SV':>4} {'Base P99':>10} {'Opt2 P99':>10} {'Opt3 P99':>10} {'Opt3vsBase':>11} {'Opt3vsOpt2':>11}"
print(hdr2)
for a, b, c in zip(sb, s2, s3):
    sv = a["sv"]
    pct_base = (c["p99"] - a["p99"])/a["p99"]*100
    pct_opt2 = (c["p99"] - b["p99"])/b["p99"]*100
    print(f"{sv:>4} {a['p99']:>10.2f} {b['p99']:>10.2f} {c['p99']:>10.2f} {pct_base:>+10.1f}% {pct_opt2:>+10.1f}%")

print()
print("=== CONCURRENT QPS (C=32) ===")
hdr3 = f"{'SV':>4} {'Base C32':>10} {'Opt2 C32':>10} {'Opt3 C32':>10} {'Opt3vsBase':>11} {'Opt3vsOpt2':>11}"
print(hdr3)
for a, b, c in zip(cb, c2, c3):
    sv = a["sv"]
    pct_base = (c["qps"] - a["qps"])/a["qps"]*100
    pct_opt2 = (c["qps"] - b["qps"])/b["qps"]*100
    print(f"{sv:>4} {a['qps']:>10.1f} {b['qps']:>10.1f} {c['qps']:>10.1f} {pct_base:>+10.1f}% {pct_opt2:>+10.1f}%")

print()
print("=== RECALL COMPARISON ===")
hdr4 = f"{'SV':>4} {'Base R':>8} {'Opt2 R':>8} {'Opt3 R':>8} {'Opt3-Opt2':>10}"
print(hdr4)
for a, b, c in zip(sb, s2, s3):
    diff = c["recall"] - b["recall"]
    print(f"{a['sv']:>4} {a['recall']:>8.4f} {b['recall']:>8.4f} {c['recall']:>8.4f} {diff:>+10.4f}")
