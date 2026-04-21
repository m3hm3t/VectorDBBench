#!/usr/bin/env python3
"""
Generate benchmark plots for perf_opt_2 report.
Outputs PNGs to results_perf_opt_2/.

Charts:
  1. Recall vs QPS (serial + concurrent C=32)
  2. Build time + Latency percentiles + P99 vs Recall
  3. DSO breakdown (pie) + Function hotspots (bar) from flamegraph profiling
"""

import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
from pathlib import Path

BASE = Path(__file__).parent
OUT_DIR = BASE / "results_perf_opt_2"
OUT_DIR.mkdir(exist_ok=True)

# ── Load data ────────────────────────────────────────────────────────────────

def load(path):
    with open(BASE / path) as f:
        return json.load(f)

hnsw_file = load("results_hnsw_avx512_v2/benchmark_results.json")
baseline  = load("results_main_baseline_v2/cohere_medium_1m/benchmark_results.json")
opt2      = load("results_perf_opt_2/cohere_medium_1m/benchmark_results.json")


def extract_serial(data, idx_key):
    results = []
    for sr in data["indexes"][idx_key]["search_results"]:
        runs = sr["runs"]
        def median(vals):
            s = sorted(vals)
            m = len(s) // 2
            return s[m] if len(s) % 2 else (s[m-1] + s[m]) / 2
        results.append({
            "sv": sr["search_param_value"],
            "recall": median([r["recall"] for r in runs]),
            "qps": median(sorted(r["qps"] for r in runs)),
            "p50": median([r["p50_ms"] for r in runs]),
            "p95": median([r["p95_ms"] for r in runs]),
            "p99": median([r["p99_ms"] for r in runs]),
            "p999": median([r["p999_ms"] for r in runs]),
        })
    results.sort(key=lambda r: r["recall"])
    return results


def extract_concurrent(data, idx_key, concurrency=32):
    results = []
    for cr in data["indexes"][idx_key]["concurrent_results"]:
        entry = cr.get("concurrency", {}).get(str(concurrency))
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


# Extract data
hnsw_serial  = extract_serial(hnsw_file, "hnsw_m32")
base_r32     = extract_serial(baseline,  "diskann_r32")
opt2_r32     = extract_serial(opt2,      "diskann_r32")

hnsw_c32     = extract_concurrent(hnsw_file, "hnsw_m32", 32)
base_r32_c32 = extract_concurrent(baseline,  "diskann_r32", 32)
opt2_r32_c32 = extract_concurrent(opt2,      "diskann_r32", 32)

# ── Colors ───────────────────────────────────────────────────────────────────

C_HNSW = "#7f7f7f"     # gray
C_BASE = "#e6b800"     # yellow
C_OPT2 = "#2ca02c"     # green


# ════════════════════════════════════════════════════════════════════════════
#  CHART 1 — Recall vs QPS (serial + concurrent)
# ════════════════════════════════════════════════════════════════════════════

fig, axes = plt.subplots(1, 2, figsize=(16, 7))

# Serial
ax = axes[0]
for label, data, color, marker, ls in [
    ("HNSW (pgvector, m=32)",               hnsw_serial, C_HNSW, "s", "--"),
    ("DiskANN R32 — baseline (main)",       base_r32,    C_BASE, "o", "--"),
    ("DiskANN R32 — perf_opt_2",            opt2_r32,    C_OPT2, "o", "-"),
]:
    ax.plot([d["recall"] for d in data], [d["qps"] for d in data],
            marker=marker, markersize=5, linestyle=ls, linewidth=1.8,
            label=label, color=color, alpha=0.9)
ax.set_xlabel("Recall@10", fontsize=12)
ax.set_ylabel("QPS (serial, single client)", fontsize=12)
ax.set_title("Serial — Recall vs QPS", fontsize=13, fontweight="bold")
ax.set_yscale("log")
ax.legend(fontsize=8.5, loc="upper right")
ax.grid(True, alpha=0.3, which="both")
ax.set_xlim(0.88, 1.002)
ax.set_xticks([i/100 for i in range(88, 101)])
ax.tick_params(axis='x', labelsize=8)

# Concurrent
ax = axes[1]
for label, data, color, marker, ls in [
    ("HNSW (pgvector, m=32)",               hnsw_c32,     C_HNSW, "s", "--"),
    ("DiskANN R32 — baseline (main)",       base_r32_c32, C_BASE, "o", "--"),
    ("DiskANN R32 — perf_opt_2",            opt2_r32_c32, C_OPT2, "o", "-"),
]:
    ax.plot([d["recall"] for d in data], [d["qps"] for d in data],
            marker=marker, markersize=5, linestyle=ls, linewidth=1.8,
            label=label, color=color, alpha=0.9)
ax.set_xlabel("Recall@10", fontsize=12)
ax.set_ylabel("QPS (C=32)", fontsize=12)
ax.set_title("Concurrent (32 clients) — Recall vs QPS", fontsize=13, fontweight="bold")
ax.set_yscale("log")
ax.legend(fontsize=8.5, loc="upper right")
ax.grid(True, alpha=0.3, which="both")
ax.set_xlim(0.88, 1.002)
ax.set_xticks([i/100 for i in range(88, 101)])
ax.tick_params(axis='x', labelsize=8)
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{x:,.0f}"))

fig.suptitle("Cohere-Medium-1M (768-dim, cosine, K=10) — perf_opt_2 vs baseline",
             fontsize=14, fontweight="bold", y=1.02)
fig.tight_layout(rect=[0, 0, 1, 0.96])
outpath = OUT_DIR / "recall_vs_qps.png"
fig.savefig(outpath, dpi=150, bbox_inches="tight")
print(f"Saved: {outpath}")
plt.close(fig)


# ════════════════════════════════════════════════════════════════════════════
#  CHART 2 — Build time + Latency percentiles + P99 vs Recall
# ════════════════════════════════════════════════════════════════════════════

fig, axes = plt.subplots(1, 3, figsize=(18, 6.5))

# QPS comparison at representative recall points
ax = axes[0]
# Pick sv=75 (~0.977 recall) for DiskANN, ef=100 (~0.977) for HNSW
hnsw_pt = next(d for d in hnsw_serial if d["sv"] == 100)
base_pt = next(d for d in base_r32 if d["sv"] == 75)
opt2_pt = next(d for d in opt2_r32 if d["sv"] == 75)
hnsw_c = next(d for d in hnsw_c32 if d["sv"] == 100)
base_c = next(d for d in base_r32_c32 if d["sv"] == 75)
opt2_c = next(d for d in opt2_r32_c32 if d["sv"] == 75)

x = np.arange(3)
width = 0.28
labels_qps = [f"HNSW m=32\n(R={hnsw_pt['recall']:.3f})",
              f"DiskANN R32\nbaseline (R={base_pt['recall']:.3f})",
              f"DiskANN R32\nperf_opt_2 (R={opt2_pt['recall']:.3f})"]
serial_vals = [hnsw_pt["qps"], base_pt["qps"], opt2_pt["qps"]]
conc_vals = [hnsw_c["qps"], base_c["qps"], opt2_c["qps"]]

bars_s = ax.bar(x - width/2, serial_vals, width, label="Serial (1 client)",
                color=[C_HNSW, C_BASE, C_OPT2], alpha=0.85, edgecolor="white")
bars_c = ax.bar(x + width/2, [v/10 for v in conc_vals], width, label="Concurrent C=32 (÷10)",
                color=[C_HNSW, C_BASE, C_OPT2], alpha=0.45, edgecolor="white", hatch="//")
for bar, v in zip(bars_s, serial_vals):
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 5,
            f"{v:.0f}", ha="center", va="bottom", fontsize=8, fontweight="bold")
for bar, v in zip(bars_c, conc_vals):
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 5,
            f"{v:,.0f}", ha="center", va="bottom", fontsize=7)
ax.set_xticks(x)
ax.set_xticklabels(labels_qps, fontsize=8)
ax.set_ylabel("QPS", fontsize=11)
ax.set_title("QPS at ~97.7% Recall", fontsize=13, fontweight="bold")
ax.legend(fontsize=8)
ax.grid(axis="y", alpha=0.3)

# Latency percentiles at ~95% recall
ax = axes[1]
sv_target = 30
hnsw_ef_target = 40
h32 = next(d for d in hnsw_serial if d["sv"] == hnsw_ef_target)
b32 = next(d for d in base_r32 if d["sv"] == sv_target)
o32 = next(d for d in opt2_r32 if d["sv"] == sv_target)

x = np.arange(4)
width = 0.25
percentiles = ["p50", "p95", "p99", "p999"]
p_labels = ["P50", "P95", "P99", "P99.9"]
bars0 = ax.bar(x - width, [h32[p] for p in percentiles], width,
               label=f"HNSW m=32 (R@10={h32['recall']:.3f})", color=C_HNSW, alpha=0.85)
bars1 = ax.bar(x,         [b32[p] for p in percentiles], width,
               label=f"DiskANN R32 baseline (R@10={b32['recall']:.3f})", color=C_BASE, alpha=0.85)
bars2 = ax.bar(x + width, [o32[p] for p in percentiles], width,
               label=f"DiskANN R32 perf_opt_2 (R@10={o32['recall']:.3f})", color=C_OPT2, alpha=0.85)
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

# P99 vs Recall
ax = axes[2]
for label, data, color, marker, ls in [
    ("HNSW (pgvector, m=32)",          hnsw_serial, C_HNSW, "s", "--"),
    ("DiskANN R32 — baseline",         base_r32,    C_BASE, "o", "--"),
    ("DiskANN R32 — perf_opt_2",       opt2_r32,    C_OPT2, "o", "-"),
]:
    ax.plot([d["recall"] for d in data], [d["p99"] for d in data],
            marker=marker, markersize=5, linestyle=ls, linewidth=1.8,
            label=label, color=color, alpha=0.9)
ax.set_xlabel("Recall@10", fontsize=11)
ax.set_ylabel("P99 Latency (ms)", fontsize=11)
ax.set_title("P99 Latency vs Recall", fontsize=13, fontweight="bold")
ax.legend(fontsize=8.5)
ax.grid(True, alpha=0.3)
ax.set_xlim(0.88, 1.002)
ax.set_xticks([i/100 for i in range(88, 101)])
ax.tick_params(axis='x', labelsize=8)

fig.suptitle("Cohere-Medium-1M — QPS & Latency Comparison (perf_opt_2)",
             fontsize=14, fontweight="bold", y=1.02)
fig.tight_layout(rect=[0, 0, 1, 0.96])
outpath = OUT_DIR / "qps_and_latency.png"
fig.savefig(outpath, dpi=150, bbox_inches="tight")
print(f"Saved: {outpath}")
plt.close(fig)


# ════════════════════════════════════════════════════════════════════════════
#  CHART 3 — DSO Breakdown (pie) + Function Hotspots (horizontal bar)
# ════════════════════════════════════════════════════════════════════════════

# DSO data from profiling reports
dso_sv75 = {
    "pg_diskann.so": 47.78,
    "postgres": 39.73,
    "libc.so.6": 10.86,
    "other": 1.63,  # unknown + vector.so + ld + vdso + libm
}
dso_sv200 = {
    "pg_diskann.so": 50.57,
    "postgres": 35.58,
    "libc.so.6": 12.97,
    "other": 0.88,
}

# Function hotspots (pg_diskann.so self time, sv75)
# Categories based on Rust crate origin:
#   diskann library  = diskann::, diskann_wide::, diskann_vector:: (core search algorithm)
#   pg_diskann ext   = pg_diskann::, pgrx::, cee_scape:: (extension wrapper/FFI)
#   data structures  = hashbrown::, core::hash:: (support code used by the algorithm)
func_sv75 = [
    ("V4::run_function_with_2\n(AVX-512 distance)",   22.08, "lib"),
    ("DiskANNIndex::search_internal\n(graph traversal)", 10.22, "lib"),
    ("NeighborPriorityQueue::insert",                  5.29,  "lib"),
    ("HashMap::insert\n(visited set)",                 2.29,  "ds"),
    ("PgIndexStore::get_neighbors",                    1.69,  "ext"),
    ("RawTable::reserve_rehash",                       1.16,  "ds"),
    ("hash_one",                                       1.01,  "ds"),
    ("ContainsSimd::contains_simd",                    0.51,  "lib"),
    ("check_active_thread (pgrx)",                     0.39,  "ext"),
    ("BufferProvider::get_buffer",                     0.33,  "ext"),
]

func_sv200 = [
    ("V4::run_function_with_2\n(AVX-512 distance)",   21.53, "lib"),
    ("DiskANNIndex::search_internal\n(graph traversal)", 10.27, "lib"),
    ("NeighborPriorityQueue::insert",                  9.25,  "lib"),
    ("HashMap::insert\n(visited set)",                 2.41,  "ds"),
    ("PgIndexStore::get_neighbors",                    1.65,  "ext"),
    ("hash_one",                                       0.95,  "ds"),
    ("RawTable::reserve_rehash",                       0.88,  "ds"),
    ("ContainsSimd::contains_simd",                    0.62,  "lib"),
    ("check_active_thread (pgrx)",                     0.37,  "ext"),
    ("BufferProvider::get_buffer",                     0.29,  "ext"),
]

fig, axes = plt.subplots(2, 2, figsize=(18, 14))

# Color maps for DSOs
dso_colors = {
    "pg_diskann.so": "#2ca02c",
    "postgres":      "#1f77b4",
    "libc.so.6":     "#ff7f0e",
    "other":         "#d3d3d3",
}

# Color map by category
CAT_COLORS = {
    "lib": "#2ca02c",   # green  = diskann library (core search algorithm)
    "ds":  "#1f77b4",   # blue   = data structures (hashbrown, hashing)
    "ext": "#ff7f0e",   # orange = pg_diskann extension (wrapper/FFI/buffer)
}
func_colors_sv75  = [CAT_COLORS[cat] for _, _, cat in func_sv75]
func_colors_sv200 = [CAT_COLORS[cat] for _, _, cat in func_sv200]

# DSO pie — sv75
ax = axes[0, 0]
labels_pie = list(dso_sv75.keys())
sizes = list(dso_sv75.values())
colors_pie = [dso_colors[k] for k in labels_pie]
wedges, texts, autotexts = ax.pie(sizes, labels=labels_pie, autopct='%1.1f%%',
                                   colors=colors_pie, startangle=90,
                                   textprops={'fontsize': 10})
for at in autotexts:
    at.set_fontsize(9)
    at.set_fontweight("bold")
ax.set_title("DSO Breakdown — sv=75 (25K samples)", fontsize=12, fontweight="bold")

# DSO pie — sv200
ax = axes[0, 1]
labels_pie = list(dso_sv200.keys())
sizes = list(dso_sv200.values())
colors_pie = [dso_colors[k] for k in labels_pie]
wedges, texts, autotexts = ax.pie(sizes, labels=labels_pie, autopct='%1.1f%%',
                                   colors=colors_pie, startangle=90,
                                   textprops={'fontsize': 10})
for at in autotexts:
    at.set_fontsize(9)
    at.set_fontweight("bold")
ax.set_title("DSO Breakdown — sv=200 (28K samples)", fontsize=12, fontweight="bold")

from matplotlib.patches import Patch
legend_handles = [
    Patch(color="#2ca02c", label="diskann library (core algorithm)"),
    Patch(color="#1f77b4", label="Data structures (hashbrown/hashing)"),
    Patch(color="#ff7f0e", label="pg_diskann extension (wrapper/FFI)"),
]

# Function hotspots — sv75
ax = axes[1, 0]
names = [n for n, _, _ in reversed(func_sv75)]
pcts = [p for _, p, _ in reversed(func_sv75)]
cols = list(reversed(func_colors_sv75))
bars = ax.barh(names, pcts, color=cols, alpha=0.85, edgecolor="white", linewidth=0.5)
for bar, p in zip(bars, pcts):
    ax.text(bar.get_width() + 0.2, bar.get_y() + bar.get_height()/2,
            f"{p:.1f}%", va="center", fontsize=9)
ax.set_xlabel("Self Time (%)", fontsize=11)
ax.set_title("pg_diskann.so Function Hotspots — sv=75", fontsize=12, fontweight="bold")
ax.set_xlim(0, 26)
ax.grid(axis="x", alpha=0.3)
ax.legend(handles=legend_handles, fontsize=8, loc="lower right")

# Function hotspots — sv200
ax = axes[1, 1]
names = [n for n, _, _ in reversed(func_sv200)]
pcts = [p for _, p, _ in reversed(func_sv200)]
cols = list(reversed(func_colors_sv200))
bars = ax.barh(names, pcts, color=cols, alpha=0.85, edgecolor="white", linewidth=0.5)
for bar, p in zip(bars, pcts):
    ax.text(bar.get_width() + 0.2, bar.get_y() + bar.get_height()/2,
            f"{p:.1f}%", va="center", fontsize=9)
ax.set_xlabel("Self Time (%)", fontsize=11)
ax.set_title("pg_diskann.so Function Hotspots — sv=200", fontsize=12, fontweight="bold")
ax.set_xlim(0, 26)
ax.grid(axis="x", alpha=0.3)
ax.legend(handles=legend_handles, fontsize=8, loc="lower right")

fig.suptitle("CPU Profile — perf_opt_2 (Fully Cached, 12 GB shared_buffers)",
             fontsize=14, fontweight="bold")
fig.tight_layout(rect=[0, 0, 1, 0.96])
outpath = OUT_DIR / "cpu_profile_breakdown.png"
fig.savefig(outpath, dpi=150, bbox_inches="tight")
print(f"Saved: {outpath}")
plt.close(fig)


# ════════════════════════════════════════════════════════════════════════════
#  CHART 4 — Serial QPS % improvement over baseline (bar chart)
# ════════════════════════════════════════════════════════════════════════════

fig, ax = plt.subplots(figsize=(12, 5))

svs = [d["sv"] for d in base_r32]
base_qps = {d["sv"]: d["qps"] for d in base_r32}
opt2_qps = {d["sv"]: d["qps"] for d in opt2_r32}

common_svs = [sv for sv in svs if sv in opt2_qps]
improvements = [(opt2_qps[sv] - base_qps[sv]) / base_qps[sv] * 100 for sv in common_svs]

bars = ax.bar([f"sv={sv}" for sv in common_svs], improvements,
              color=C_OPT2, alpha=0.85, edgecolor="white", linewidth=0.5)
for bar, imp in zip(bars, improvements):
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3,
            f"+{imp:.1f}%", ha="center", va="bottom", fontsize=9, fontweight="bold")

ax.axhline(y=np.mean(improvements), color="#d62728", linestyle="--", linewidth=1.5,
           label=f"Average: +{np.mean(improvements):.1f}%")
ax.set_ylabel("QPS Improvement (%)", fontsize=12)
ax.set_xlabel("Search Volume", fontsize=12)
ax.set_title("Serial QPS Improvement: perf_opt_2 vs baseline (main)",
             fontsize=13, fontweight="bold")
ax.legend(fontsize=10)
ax.grid(axis="y", alpha=0.3)
ax.set_ylim(0, max(improvements) + 5)

fig.tight_layout()
outpath = OUT_DIR / "qps_improvement.png"
fig.savefig(outpath, dpi=150, bbox_inches="tight")
print(f"Saved: {outpath}")
plt.close(fig)


print("\nDone — all charts generated.")
