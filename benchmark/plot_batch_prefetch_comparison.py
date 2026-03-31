#!/usr/bin/env python3
"""
Generate before/after comparison plots for batch prefetch optimization.
Plots:
 1. QPS vs Recall (serial) — before/after overlay per index
 2. QPS improvement bar chart by L_is
 3. Latency reduction bar chart (P50, P99)
 4. Concurrent QPS scaling (C=1..32) at selected L_is values
 5. CPU profile comparison (stacked bar)
"""

import json
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np

# ── Paths ────────────────────────────────────────────────────────────────

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OLD_JSON = os.path.join(BASE_DIR, "results_round3_vm3", "benchmark_results.json")
NEW_JSON = os.path.join(BASE_DIR, "results_batch_prefetch", "benchmark_results.json")
OUT_DIR  = os.path.join(BASE_DIR, "results_batch_prefetch", "plots")

os.makedirs(OUT_DIR, exist_ok=True)

with open(OLD_JSON) as f:
    old = json.load(f)
with open(NEW_JSON) as f:
    new = json.load(f)

# ── Style ────────────────────────────────────────────────────────────────
plt.rcParams.update({
    "figure.dpi": 150,
    "font.size": 10,
    "axes.grid": True,
    "grid.alpha": 0.3,
})

COLORS = {
    "diskann_r32_old": "#cc4444",
    "diskann_r32_new": "#ff8888",
    "diskann_r64_old": "#2266aa",
    "diskann_r64_new": "#66aaee",
}

IDX_LABELS = {
    "diskann_r32": "DiskANN R=32",
    "diskann_r64": "DiskANN R=64",
}

# ── Helper ───────────────────────────────────────────────────────────────

def extract_serial(data, idx):
    """Return lists of (recall, qps, p50, p99, lis)."""
    recalls, qps_list, p50s, p99s, lis_vals = [], [], [], [], []
    for sr in data["indexes"][idx]["search_results"]:
        m = sr["median"]
        recalls.append(m["recall"])
        qps_list.append(m["qps"])
        p50s.append(m["p50_ms"])
        p99s.append(m["p99_ms"])
        lis_vals.append(sr["search_param_value"])
    return recalls, qps_list, p50s, p99s, lis_vals


def extract_concurrent(data, idx, target_lis):
    """Return dict of concurrency -> qps for a given L_is."""
    for cr in data["indexes"][idx]["concurrent_results"]:
        if cr["search_param_value"] == target_lis:
            result = {}
            for ck in ["1", "4", "8", "16", "32"]:
                if ck in cr["concurrency"]:
                    result[int(ck)] = cr["concurrency"][ck]["qps"]
            return result
    return {}


# ════════════════════════════════════════════════════════════════════
# Plot 1: QPS vs Recall — Before/After overlay
# ════════════════════════════════════════════════════════════════════

fig, ax = plt.subplots(figsize=(10, 7))

for idx in ["diskann_r32", "diskann_r64"]:
    r_old, q_old, _, _, lis = extract_serial(old, idx)
    r_new, q_new, _, _, _   = extract_serial(new, idx)
    
    label_old = f"{IDX_LABELS[idx]} (before)"
    label_new = f"{IDX_LABELS[idx]} (batch prefetch)"
    
    ax.plot(r_old, q_old, "o--", color=COLORS[f"{idx}_old"], label=label_old, 
            markersize=5, alpha=0.7, linewidth=1.5)
    ax.plot(r_new, q_new, "s-",  color=COLORS[f"{idx}_new"], label=label_new, 
            markersize=6, linewidth=2)
    
    # Annotate key points
    for i, l in enumerate(lis):
        if l in [50, 150, 400]:
            delta = (q_new[i]/q_old[i] - 1) * 100
            ax.annotate(f"L={l}\n+{delta:.0f}%", 
                       (r_new[i], q_new[i]),
                       textcoords="offset points", xytext=(10, 5),
                       fontsize=7, color=COLORS[f"{idx}_new"])

ax.set_xlabel("Recall@10")
ax.set_ylabel("QPS (serial, single-thread)")
ax.set_title("Batch Prefetch Optimization: QPS vs Recall\n"
             "Cohere-Medium-1M (768-dim, cosine, K=10)",
             fontsize=12)
ax.legend(loc="upper right", fontsize=9)
ax.set_xlim(0.88, 1.0)
ax.set_ylim(0)

fig.tight_layout()
fig.savefig(os.path.join(OUT_DIR, "01_qps_vs_recall_comparison.png"))
plt.close(fig)
print("  01_qps_vs_recall_comparison.png")

# ════════════════════════════════════════════════════════════════════
# Plot 2: QPS Improvement % by L_is (grouped bar)
# ════════════════════════════════════════════════════════════════════

fig, ax = plt.subplots(figsize=(10, 5))

lis_vals = [10, 20, 30, 50, 75, 100, 150, 200, 300, 400]
x = np.arange(len(lis_vals))
width = 0.35

for i, idx in enumerate(["diskann_r32", "diskann_r64"]):
    _, q_old, _, _, _ = extract_serial(old, idx)
    _, q_new, _, _, _ = extract_serial(new, idx)
    deltas = [(n/o - 1)*100 for o, n in zip(q_old, q_new)]
    
    bars = ax.bar(x + i*width, deltas, width, 
                  label=IDX_LABELS[idx], 
                  color=COLORS[f"{idx}_new"], 
                  edgecolor=COLORS[f"{idx}_old"],
                  linewidth=0.5)
    
    for bar, d in zip(bars, deltas):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3,
                f"+{d:.1f}%", ha="center", va="bottom", fontsize=7)

ax.set_xlabel("L_is (search list size)")
ax.set_ylabel("QPS Improvement (%)")
ax.set_title("Serial QPS Improvement from Batch Prefetch Optimization")
ax.set_xticks(x + width/2)
ax.set_xticklabels(lis_vals)
ax.legend()
ax.axhline(y=0, color="black", linewidth=0.5)

# Add mean line
all_deltas = []
for idx in ["diskann_r32", "diskann_r64"]:
    _, q_old, _, _, _ = extract_serial(old, idx)
    _, q_new, _, _, _ = extract_serial(new, idx)
    all_deltas.extend([(n/o - 1)*100 for o, n in zip(q_old, q_new)])
mean_d = np.mean(all_deltas)
ax.axhline(y=mean_d, color="green", linewidth=1, linestyle="--", alpha=0.7)
ax.text(len(lis_vals)-0.5, mean_d+0.3, f"Mean: +{mean_d:.1f}%", 
        color="green", fontsize=9, ha="right")

fig.tight_layout()
fig.savefig(os.path.join(OUT_DIR, "02_qps_improvement_by_lis.png"))
plt.close(fig)
print("  02_qps_improvement_by_lis.png")

# ════════════════════════════════════════════════════════════════════
# Plot 3: Latency Reduction (P50 and P99)
# ════════════════════════════════════════════════════════════════════

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

for ax, metric, metric_idx, title in [
    (ax1, "P50", 2, "P50 Latency (ms)"),
    (ax2, "P99", 3, "P99 Latency (ms)")
]:
    for idx in ["diskann_r32", "diskann_r64"]:
        r_old, _, p50_old, p99_old, lis = extract_serial(old, idx)
        r_new, _, p50_new, p99_new, _   = extract_serial(new, idx)
        
        lat_old = p50_old if metric == "P50" else p99_old
        lat_new = p50_new if metric == "P50" else p99_new
        
        ax.plot(lis, lat_old, "o--", color=COLORS[f"{idx}_old"], 
                label=f"{IDX_LABELS[idx]} (before)", markersize=4, alpha=0.7)
        ax.plot(lis, lat_new, "s-", color=COLORS[f"{idx}_new"], 
                label=f"{IDX_LABELS[idx]} (after)", markersize=5, linewidth=2)
    
    ax.set_xlabel("L_is")
    ax.set_ylabel(title)
    ax.set_title(f"{metric} Latency: Before vs After")
    ax.legend(fontsize=8)

fig.tight_layout()
fig.savefig(os.path.join(OUT_DIR, "03_latency_comparison.png"))
plt.close(fig)
print("  03_latency_comparison.png")

# ════════════════════════════════════════════════════════════════════
# Plot 4: Concurrent QPS Scaling at key L_is values
# ════════════════════════════════════════════════════════════════════

target_lis = [50, 150, 400]
fig, axes = plt.subplots(1, 3, figsize=(15, 5))

for ax, target in zip(axes, target_lis):
    for idx in ["diskann_r32", "diskann_r64"]:
        conc_old = extract_concurrent(old, idx, target)
        conc_new = extract_concurrent(new, idx, target)
        
        cs = sorted(conc_old.keys())
        qps_old = [conc_old[c] for c in cs]
        qps_new = [conc_new[c] for c in cs]
        
        ax.plot(cs, qps_old, "o--", color=COLORS[f"{idx}_old"], 
                label=f"{IDX_LABELS[idx]} (before)", markersize=5, alpha=0.7)
        ax.plot(cs, qps_new, "s-", color=COLORS[f"{idx}_new"], 
                label=f"{IDX_LABELS[idx]} (after)", markersize=6, linewidth=2)
    
    ax.set_xlabel("Concurrency")
    ax.set_ylabel("QPS")
    ax.set_title(f"L_is={target}")
    ax.legend(fontsize=7)
    ax.set_xscale("log", base=2)
    ax.set_xticks(cs)
    ax.get_xaxis().set_major_formatter(mticker.ScalarFormatter())

fig.suptitle("Concurrent QPS Scaling: Before vs After Batch Prefetch", fontsize=12)
fig.tight_layout()
fig.savefig(os.path.join(OUT_DIR, "04_concurrent_scaling.png"))
plt.close(fig)
print("  04_concurrent_scaling.png")

# ════════════════════════════════════════════════════════════════════
# Plot 5: CPU Profile Comparison (stacked bar)
# ════════════════════════════════════════════════════════════════════

# Use the diskann_r32_sv150 config as representative
before_cpu = {
    "search_buffer_prefetch": 28.9,
    "search_next_results": 17.4,
    "search_buffer_read_data": 12.8,
    "search_get_neighbors_logic": 7.4,
    "search_buffer_release": 3.3,
    "other_extension": 4.7,
    "search_priority_queue": 20.1,
    "other_core": 1.0,
    "PG": 3.7,
    "OTHER": 0.7,
}

after_cpu = {
    "search_buffer_prefetch": 0.0,
    "search_next_results": 22.0,
    "search_buffer_read_data": 15.1,
    "search_get_neighbors_logic": 19.6,
    "search_buffer_release": 4.1,
    "other_extension": 7.9,  # remaining extension
    "search_priority_queue": 25.8,  # CORE
    "other_core": 0.0,
    "PG": 4.6,
    "OTHER": 0.9,
}

categories = list(before_cpu.keys())
cat_colors = {
    "search_buffer_prefetch": "#e74c3c",
    "search_next_results": "#e67e22",
    "search_buffer_read_data": "#f1c40f",
    "search_get_neighbors_logic": "#27ae60",
    "search_buffer_release": "#16a085",
    "other_extension": "#95a5a6",
    "search_priority_queue": "#3498db",
    "other_core": "#85c1e9",
    "PG": "#9b59b6",
    "OTHER": "#bdc3c7",
}

fig, ax = plt.subplots(figsize=(10, 6))

x = np.array([0, 1.2])
labels = ["Before\n(baseline 0.6.3)", "After\n(batch prefetch)"]

bottom = np.zeros(2)
for cat in categories:
    vals = [before_cpu[cat], after_cpu[cat]]
    bars = ax.bar(x, vals, 0.6, bottom=bottom, label=cat.replace("_", " "), 
                  color=cat_colors[cat], edgecolor="white", linewidth=0.5)
    
    # Label significant segments
    for i, v in enumerate(vals):
        if v >= 3.0:
            ax.text(x[i], bottom[i] + v/2, f"{v:.1f}%", 
                   ha="center", va="center", fontsize=7, fontweight="bold",
                   color="white" if v >= 8 else "black")
    
    bottom += vals

ax.set_ylabel("CPU Time (%)")
ax.set_title("CPU Time Decomposition: diskann_r32 L_is=150\n"
             "search_buffer_prefetch eliminated by batch prefetch optimization",
             fontsize=11)
ax.set_xticks(x)
ax.set_xticklabels(labels)
ax.set_ylim(0, 105)
ax.legend(bbox_to_anchor=(1.02, 1), loc="upper left", fontsize=8)

# Add annotation for the key finding
ax.annotate("search_buffer_prefetch\nELIMINATED\n(was 28.9%)", 
           xy=(0, 14.5), xytext=(-0.8, 50),
           fontsize=10, fontweight="bold", color="#e74c3c",
           arrowprops=dict(arrowstyle="->", color="#e74c3c", lw=1.5),
           ha="center")

fig.tight_layout()
fig.savefig(os.path.join(OUT_DIR, "05_cpu_profile_comparison.png"))
plt.close(fig)
print("  05_cpu_profile_comparison.png")

# ════════════════════════════════════════════════════════════════════
# Plot 6: Build Time Comparison
# ════════════════════════════════════════════════════════════════════

fig, ax = plt.subplots(figsize=(8, 4))

idxs = ["diskann_r32", "diskann_r64"]
x = np.arange(len(idxs))
width = 0.35

build_old = [old["indexes"][idx]["build_time_s"] for idx in idxs]
build_new = [new["indexes"][idx]["build_time_s"] for idx in idxs]

bars1 = ax.bar(x - width/2, build_old, width, label="Before", color="#cc4444", alpha=0.8)
bars2 = ax.bar(x + width/2, build_new, width, label="After (batch prefetch)", color="#66aaee", alpha=0.8)

for b1, b2 in zip(bars1, bars2):
    delta = (b2.get_height()/b1.get_height() - 1) * 100
    ax.text(b2.get_x() + b2.get_width()/2, b2.get_height() + 5,
            f"{delta:+.1f}%", ha="center", fontsize=9, fontweight="bold", color="green")

ax.set_ylabel("Build Time (seconds)")
ax.set_title("Index Build Time: Before vs After")
ax.set_xticks(x)
ax.set_xticklabels([IDX_LABELS[idx] for idx in idxs])
ax.legend()

fig.tight_layout()
fig.savefig(os.path.join(OUT_DIR, "06_build_time_comparison.png"))
plt.close(fig)
print("  06_build_time_comparison.png")

print(f"\nAll plots saved to {OUT_DIR}/")
