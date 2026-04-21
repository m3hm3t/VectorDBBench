#!/usr/bin/env python3
"""
Generate two benchmark charts:
  1. Recall vs QPS (Pareto frontier) — HNSW, DiskANN baseline, DiskANN with optimizations
  2. Index build time + latency percentiles comparison
"""

import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
from pathlib import Path

BASE = Path(__file__).parent
OUT_DIR = BASE / "results_perf_opt_1_v2"
OUT_DIR.mkdir(exist_ok=True)

# ── Load data ────────────────────────────────────────────────────────────────

def load(path):
    with open(BASE / path) as f:
        return json.load(f)

hnsw_file    = load("report_round8/cohere_medium_1m/benchmark_results.json")
baseline     = load("results_main_baseline_v2/cohere_medium_1m/benchmark_results.json")
optimized    = load("results_perf_opt_1_v2/cohere_medium_1m/benchmark_results.json")


def extract_serial(data, idx_key):
    """Return lists of (recall, qps_median, p50, p95, p99, p999) sorted by recall.
    Uses MEDIAN across runs for QPS/latencies (median of 5 runs)."""
    results = []
    for sr in data["indexes"][idx_key]["search_results"]:
        runs = sr["runs"]
        n = len(runs)
        # Median QPS (sort and pick middle)
        qps_sorted = sorted(r["qps"] for r in runs)
        qps_med = qps_sorted[n // 2] if n % 2 == 1 else (qps_sorted[n//2 - 1] + qps_sorted[n//2]) / 2
        # Median latencies and recall
        def median(vals):
            s = sorted(vals)
            m = len(s) // 2
            return s[m] if len(s) % 2 == 1 else (s[m-1] + s[m]) / 2
        results.append({
            "sv": sr["search_param_value"],
            "recall": median([r["recall"] for r in runs]),
            "qps": qps_med,
            "p50": median([r["p50_ms"] for r in runs]),
            "p95": median([r["p95_ms"] for r in runs]),
            "p99": median([r["p99_ms"] for r in runs]),
            "p999": median([r["p999_ms"] for r in runs]),
        })
    results.sort(key=lambda r: r["recall"])
    return results


def extract_concurrent(data, idx_key, concurrency=32):
    """Return list of (recall, qps, p50, p99) for a given concurrency level."""
    results = []
    for cr in data["indexes"][idx_key]["concurrent_results"]:
        conc_dict = cr.get("concurrency", {})
        entry = conc_dict.get(str(concurrency))
        if entry:
            results.append({
                "sv": cr["search_param_value"],
                "recall": entry["recall"],
                "qps": entry["qps"],
                "p50": entry["p50_ms"],
                "p99": entry["p99_ms"],
            })
    results.sort(key=lambda r: r["recall"])
    return results


# Extract serial data for R32 (main comparison index)
hnsw_serial   = extract_serial(hnsw_file, "hnsw_m32")
base_r32      = extract_serial(baseline,  "diskann_r32")
opt_r32       = extract_serial(optimized, "diskann_r32")

# Concurrent C=32
hnsw_c32      = extract_concurrent(hnsw_file, "hnsw_m32", 32)
base_r32_c32  = extract_concurrent(baseline,  "diskann_r32", 32)
opt_r32_c32   = extract_concurrent(optimized, "diskann_r32", 32)

# ── Color palette ────────────────────────────────────────────────────────────

C_HNSW     = "#7f7f7f"   # gray
C_BASE_R32 = "#e6b800"   # yellow
C_OPT_R32  = "#2ca02c"   # green


# ══════════════════════════════════════════════════════════════════════════════
#  GRAPH 1 — Recall vs QPS  (serial + concurrent subplots)
# ══════════════════════════════════════════════════════════════════════════════

fig, axes = plt.subplots(1, 2, figsize=(16, 7))

# --- Serial subplot ---
ax = axes[0]
for label, data, color, marker, ls in [
    ("HNSW (pgvector, m=32)",            hnsw_serial, C_HNSW,     "s", "--"),
    ("DiskANN R32 — baseline",           base_r32,    C_BASE_R32, "o", "--"),
    ("DiskANN R32 — with optimizations", opt_r32,     C_OPT_R32,  "o", "-"),
]:
    recalls = [d["recall"] for d in data]
    qps     = [d["qps"]    for d in data]
    ax.plot(recalls, qps, marker=marker, markersize=5, linestyle=ls,
            linewidth=1.8, label=label, color=color, alpha=0.9)

ax.set_xlabel("Recall@10", fontsize=12)
ax.set_ylabel("QPS (serial, single client)", fontsize=12)
ax.set_title("Serial — Recall vs QPS", fontsize=13, fontweight="bold")
ax.legend(fontsize=8.5, loc="upper right")
ax.grid(True, alpha=0.3)
ax.set_xlim(0.88, 1.002)
ax.set_xticks([i/100 for i in range(88, 101)])
ax.tick_params(axis='x', labelsize=8)

# --- Concurrent subplot ---
ax = axes[1]
for label, data, color, marker, ls in [
    ("HNSW (pgvector, m=32)",            hnsw_c32,     C_HNSW,     "s", "--"),
    ("DiskANN R32 — baseline",           base_r32_c32, C_BASE_R32, "o", "--"),
    ("DiskANN R32 — with optimizations", opt_r32_c32,  C_OPT_R32,  "o", "-"),
]:
    recalls = [d["recall"] for d in data]
    qps     = [d["qps"]    for d in data]
    ax.plot(recalls, qps, marker=marker, markersize=5, linestyle=ls,
            linewidth=1.8, label=label, color=color, alpha=0.9)

ax.set_xlabel("Recall@10", fontsize=12)
ax.set_ylabel("QPS (C=32)", fontsize=12)
ax.set_title("Concurrent (32 clients) — Recall vs QPS", fontsize=13, fontweight="bold")
ax.legend(fontsize=8.5, loc="upper right")
ax.grid(True, alpha=0.3)
ax.set_xlim(0.88, 1.002)
ax.set_xticks([i/100 for i in range(88, 101)])
ax.tick_params(axis='x', labelsize=8)
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{x:,.0f}"))

fig.suptitle("Cohere-Medium-1M (768-dim, cosine, K=10) — pg_diskann v0.7.1 on D32s_v6",
             fontsize=14, fontweight="bold", y=1.06)
fig.text(0.5, 0.98,
    "Optimized DiskANN R32 achieves ~20% higher QPS than baseline at every recall level (serial and concurrent).\n"
    "HNSW delivers higher serial QPS at recall < 0.95; DiskANN provides higher throughput under concurrency.",
    ha="center", fontsize=10, fontstyle="italic", color="#444444")
fig.tight_layout(rect=[0, 0, 1, 0.93])

outpath = OUT_DIR / "recall_vs_qps.png"
fig.savefig(outpath, dpi=150, bbox_inches="tight")
print(f"Saved: {outpath}")
plt.close(fig)


# ══════════════════════════════════════════════════════════════════════════════
#  GRAPH 2 — Build time + Latency percentiles
# ══════════════════════════════════════════════════════════════════════════════

fig, axes = plt.subplots(1, 3, figsize=(18, 6.5))

# --- Build time subplot ---
ax = axes[0]
labels = ["HNSW\nm=32", "DiskANN R32\nbaseline", "DiskANN R32\noptimized"]
build_times = [
    hnsw_file["indexes"]["hnsw_m32"]["build_time_s"],
    baseline["indexes"]["diskann_r32"]["build_time_s"],
    optimized["indexes"]["diskann_r32"]["build_time_s"],
]
colors_build = [C_HNSW, C_BASE_R32, C_OPT_R32]

bars = ax.bar(labels, build_times, color=colors_build, alpha=0.85, edgecolor="white", linewidth=0.5)
for bar, t in zip(bars, build_times):
    ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 5,
            f"{t:.0f}s", ha="center", va="bottom", fontsize=9, fontweight="bold")
ax.set_ylabel("Build Time (seconds)", fontsize=11)
ax.set_title("Index Build Time", fontsize=13, fontweight="bold")
ax.grid(axis="y", alpha=0.3)

# --- Latency percentile comparison at ~95% recall ---
# HNSW ef=40 → recall ~0.976, DiskANN R32 sv=30 → recall ~0.95
# We pick a similar high-recall operating point for each index.

ax = axes[1]
sv_target = 30  # DiskANN R32 search volume
hnsw_ef_target = 40  # HNSW ef_search (recall ~0.976)

h32 = next(d for d in hnsw_serial if d["sv"] == hnsw_ef_target)
b32 = next(d for d in base_r32 if d["sv"] == sv_target)
o32 = next(d for d in opt_r32  if d["sv"] == sv_target)

x = np.arange(4)
width = 0.25
percentiles = ["p50", "p95", "p99", "p999"]
p_labels = ["P50", "P95", "P99", "P99.9"]

hnsw_vals = [h32[p] for p in percentiles]
base_vals = [b32[p] for p in percentiles]
opt_vals  = [o32[p] for p in percentiles]

bars0 = ax.bar(x - width, hnsw_vals, width, label=f"HNSW m=32 (R@10={h32['recall']:.3f})",
               color=C_HNSW, alpha=0.85)
bars1 = ax.bar(x,         base_vals, width, label=f"DiskANN R32 baseline (R@10={b32['recall']:.3f})",
               color=C_BASE_R32, alpha=0.85)
bars2 = ax.bar(x + width, opt_vals,  width, label=f"DiskANN R32 optimized (R@10={o32['recall']:.3f})",
               color=C_OPT_R32, alpha=0.85)

for bars in [bars0, bars1, bars2]:
    for bar in bars:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2, h + 0.02,
                f"{h:.2f}", ha="center", va="bottom", fontsize=7.5)

ax.set_xticks(x)
ax.set_xticklabels(p_labels, fontsize=10)
ax.set_ylabel("Latency (ms)", fontsize=11)
ax.set_title("Latency Percentiles at ~95% Recall", fontsize=13, fontweight="bold")
ax.legend(fontsize=8)
ax.grid(axis="y", alpha=0.3)

# --- P99 Latency vs Recall (HNSW, DiskANN R32 baseline, R32 optimized) ---
ax = axes[2]
for label, data, color, marker, ls in [
    ("HNSW (pgvector, m=32)",            hnsw_serial, C_HNSW,     "s", "--"),
    ("DiskANN R32 — baseline",           base_r32,    C_BASE_R32, "o", "--"),
    ("DiskANN R32 — with optimizations", opt_r32,     C_OPT_R32,  "o", "-"),
]:
    recalls = [d["recall"] for d in data]
    p99     = [d["p99"]    for d in data]
    ax.plot(recalls, p99, marker=marker, markersize=5, linestyle=ls,
            linewidth=1.8, label=label, color=color, alpha=0.9)

ax.set_xlabel("Recall@10", fontsize=11)
ax.set_ylabel("P99 Latency (ms)", fontsize=11)
ax.set_title("P99 Latency vs Recall", fontsize=13, fontweight="bold")
ax.legend(fontsize=8.5)
ax.grid(True, alpha=0.3)
ax.set_xlim(0.88, 1.002)
ax.set_xticks([i/100 for i in range(88, 101)])
ax.tick_params(axis='x', labelsize=8)

fig.suptitle("Cohere-Medium-1M — Build Time & Latency Comparison",
             fontsize=14, fontweight="bold", y=1.06)
fig.text(0.5, 0.98,
    "Optimized DiskANN R32 builds ~14% faster than baseline (250 s vs 292 s). "
    "At comparable recall (~0.95), optimized P99 latency is ~16% lower.\n"
    "P99 latency is consistently lower across all recall levels for the optimized configuration.",
    ha="center", fontsize=10, fontstyle="italic", color="#444444")
fig.tight_layout(rect=[0, 0, 1, 0.93])

outpath = OUT_DIR / "build_time_and_latency.png"
fig.savefig(outpath, dpi=150, bbox_inches="tight")
print(f"Saved: {outpath}")
plt.close(fig)

print("\nDone — both charts generated.")
