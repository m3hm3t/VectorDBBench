#!/usr/bin/env python3
"""Generate cross-round plots for the bottleneck analysis document."""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import os

OUTDIR = "/root/VectorDBBench/benchmark/bottleneck_plots"
os.makedirs(OUTDIR, exist_ok=True)

# Color scheme
C_HNSW = "#2196F3"
C_DA32 = "#FF9800"
C_DA64 = "#F44336"

# ─── Data from all rounds (recall-matched) ────────────────────────────────────

# Recall vs QPS — per dataset (serial, HNSW vs DA-r64)
datasets = {
    "Cohere 1M (768d)": {
        "hnsw":  {"recall": [0.887, 0.948, 0.976, 0.992, 0.997, 0.998, 0.999],
                  "qps":    [1059,   775,   511,   253,   140,    74,    60]},
        "da_r64":{"recall": [0.944, 0.981, 0.989, 0.993, 0.997, 0.999],
                  "qps":    [ 569,   351,   263,   153,    76,    34]},
        "da_r32":{"recall": [0.892, 0.950, 0.966, 0.983, 0.991, 0.995],
                  "qps":    [ 849,   441,   324,   271,   148,    69]},
    },
    "Cohere 10M (768d)": {
        "hnsw":  {"recall": [0.862, 0.932, 0.964, 0.980, 0.987, 0.989, 0.993, 0.994, 0.997, 0.998],
                  "qps":    [ 944,   679,   460,   331,   230,   186,   126,   100,    66,    50]},
        "da_r64":{"recall": [0.927, 0.955, 0.966, 0.981, 0.987, 0.989, 0.993, 0.995, 0.996, 0.997],
                  "qps":    [ 487,   385,   318,   234,   173,   135,    89,    64,    40,    24]},
        "da_r32":{"recall": [0.838, 0.898, 0.920, 0.950, 0.963, 0.970, 0.981, 0.984, 0.987, 0.989],
                  "qps":    [ 721,   607,   516,   392,   306,   247,   177,   137,    88,    64]},
    },
    "Bioasq 1M (1024d)": {
        "hnsw":  {"recall": [0.695, 0.784, 0.859, 0.898, 0.928, 0.940, 0.957, 0.966, 0.977, 0.982],
                  "qps":    [ 999,   724,   493,   358,   258,   213,   150,   121,    83,    66]},
        "da_r64":{"recall": [0.823, 0.866, 0.893, 0.920, 0.941, 0.952, 0.966, 0.975, 0.983, 0.987],
                  "qps":    [ 485,   383,   316,   238,   181,   145,   102,    76,    50,    35]},
        "da_r32":{"recall": [0.751, 0.806, 0.838, 0.878, 0.907, 0.924, 0.943, 0.954, 0.969, 0.976],
                  "qps":    [ 773,   624,   530,   407,   316,   257,   190,   148,    99,    74]},
    },
    "Glove 1M (200d)": {
        "hnsw":  {"recall": [0.810, 0.855, 0.897, 0.914, 0.926, 0.933, 0.942, 0.948, 0.957, 0.962],
                  "qps":    [1389,   920,   579,   418,   296,   236,   169,   132,    90,    71]},
        "da_r64":{"recall": [0.858, 0.891, 0.906, 0.916, 0.924, 0.931, 0.938, 0.942, 0.952, 0.960],
                  "qps":    [ 672,   493,   434,   307,   219,   165,   102,    74,    42,    29]},
        "da_r32":{"recall": [0.719, 0.771, 0.796, 0.823, 0.848, 0.864, 0.887, 0.896, 0.912, 0.922],
                  "qps":    [1122,   836,   700,   553,   417,   335,   236,   179,   109,    76]},
    },
    "GIST 1M (960d, L2)": {
        "hnsw":  {"recall": [0.822, 0.892, 0.937, 0.960, 0.977, 0.983, 0.989, 0.992, 0.996, 0.996],
                  "qps":    [ 888,   612,   390,   275,   190,   158,   109,    89,    62,    51]},
        "da_r64":{"recall": [0.870, 0.918, 0.940, 0.963, 0.974, 0.982, 0.988, 0.991, 0.994, 0.996],
                  "qps":    [ 484,   366,   307,   226,   165,   132,    90,    67,    43,    31]},
        "da_r32":{"recall": [0.760, 0.822, 0.863, 0.903, 0.928, 0.943, 0.962, 0.971, 0.981, 0.985],
                  "qps":    [ 746,   592,   499,   378,   288,   234,   170,   132,    87,    64]},
    },
}

# ─── Plot 1: All-dataset Recall vs QPS (HNSW only — cross-dataset comparison) ─
def plot_01_cross_dataset_recall_qps():
    fig, ax = plt.subplots(figsize=(11, 7))
    colors = ["#2196F3", "#F44336", "#4CAF50", "#FF9800", "#9C27B0"]
    markers = ["o", "s", "D", "^", "v"]
    
    for i, (name, d) in enumerate(datasets.items()):
        ax.plot(d["hnsw"]["recall"], d["hnsw"]["qps"], 
                color=colors[i], marker=markers[i], linewidth=2, markersize=7,
                label=f"HNSW — {name}", zorder=3)
        ax.plot(d["da_r64"]["recall"], d["da_r64"]["qps"],
                color=colors[i], marker=markers[i], linewidth=1.5, markersize=5,
                linestyle="--", alpha=0.6, label=f"DA-r64 — {name}", zorder=2)
    
    ax.set_xlabel("Recall@10", fontsize=13)
    ax.set_ylabel("QPS (single-thread)", fontsize=13)
    ax.set_title("Recall vs QPS — All Datasets (Solid = HNSW, Dashed = DiskANN-r64)", fontsize=14, fontweight="bold")
    ax.legend(fontsize=8, loc="upper right", ncol=2)
    ax.grid(True, alpha=0.3)
    ax.set_xlim(0.65, 1.005)
    fig.tight_layout()
    fig.savefig(f"{OUTDIR}/01_cross_dataset_recall_vs_qps.png", dpi=150)
    plt.close(fig)
    print(f"  → {OUTDIR}/01_cross_dataset_recall_vs_qps.png")


# ─── Plot 2: HNSW advantage vs dimension (bar chart) ─────────────────────────
def plot_02_advantage_vs_dimension():
    dims = [200, 768, 960, 1024]
    labels = ["Glove\n200d", "Cohere\n768d", "GIST\n960d", "Bioasq\n1024d"]
    
    # HNSW vs DA-r64 advantage at ~0.94 and ~0.96 recall
    adv_094 = [128, 52, 27, 18]   # % advantage
    adv_096 = [210, 70, 22, 19]   # % advantage

    x = np.arange(len(dims))
    w = 0.35
    
    fig, ax = plt.subplots(figsize=(10, 6))
    bars1 = ax.bar(x - w/2, adv_094, w, label="@ ~0.94 recall", color="#2196F3", edgecolor="white", linewidth=0.5)
    bars2 = ax.bar(x + w/2, adv_096, w, label="@ ~0.96 recall", color="#F44336", edgecolor="white", linewidth=0.5)
    
    # Add value labels on bars
    for bar in bars1:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2, h + 3, f"+{h}%", ha="center", va="bottom", fontsize=11, fontweight="bold")
    for bar in bars2:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2, h + 3, f"+{h}%", ha="center", va="bottom", fontsize=11, fontweight="bold")
    
    ax.set_xlabel("Dataset / Dimensionality", fontsize=13)
    ax.set_ylabel("HNSW QPS Advantage over DiskANN-r64 (%)", fontsize=13)
    ax.set_title("HNSW Advantage Shrinks with Higher Dimensions", fontsize=14, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=12)
    ax.legend(fontsize=12)
    ax.grid(axis="y", alpha=0.3)
    ax.set_ylim(0, 250)
    
    # Add trend arrow
    ax.annotate("", xy=(3.3, 30), xytext=(0.0, 220),
                arrowprops=dict(arrowstyle="->", color="gray", lw=2, ls="--"))
    ax.text(1.5, 180, "Gap narrows\nas dim increases", fontsize=11, color="gray",
            ha="center", style="italic")
    
    fig.tight_layout()
    fig.savefig(f"{OUTDIR}/02_hnsw_advantage_vs_dimension.png", dpi=150)
    plt.close(fig)
    print(f"  → {OUTDIR}/02_hnsw_advantage_vs_dimension.png")


# ─── Plot 3: Recall-matched latency comparison (grouped bar chart) ────────────
def plot_03_latency_comparison():
    """Compare P50 latency at matched recall across datasets."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 6), sharey=False)
    
    # Cohere 1M at recall ~0.992
    ax = axes[0]
    algos = ["HNSW\nef=100", "DA-r32\nL=200", "DA-r64\nL=100"]
    p50 = [4.01, 6.85, 6.55]
    colors = [C_HNSW, C_DA32, C_DA64]
    bars = ax.bar(algos, p50, color=colors, edgecolor="white", width=0.6)
    for b in bars:
        ax.text(b.get_x() + b.get_width()/2, b.get_height() + 0.1, f"{b.get_height():.1f}ms", 
                ha="center", fontsize=11, fontweight="bold")
    ax.set_title("Cohere 1M (768d)\nR@10 ≈ 0.992", fontsize=12, fontweight="bold")
    ax.set_ylabel("P50 Latency (ms)", fontsize=12)
    ax.set_ylim(0, max(p50)*1.3)
    ax.grid(axis="y", alpha=0.3)
    
    # Glove at recall ~0.94
    ax = axes[1]
    algos = ["HNSW\nef=200", "DA-r32\nL=300*", "DA-r64\nL=200"]
    p50 = [6.03, 9.11, 13.36]
    bars = ax.bar(algos, p50, color=colors, edgecolor="white", width=0.6)
    for b in bars:
        ax.text(b.get_x() + b.get_width()/2, b.get_height() + 0.2, f"{b.get_height():.1f}ms", 
                ha="center", fontsize=11, fontweight="bold")
    ax.set_title("Glove 1M (200d)\nR@10 ≈ 0.94", fontsize=12, fontweight="bold")
    ax.set_ylim(0, max(p50)*1.3)
    ax.grid(axis="y", alpha=0.3)
    
    # Bioasq at recall ~0.95
    ax = axes[2]
    algos = ["HNSW\nef=200", "DA-r32\nL=200", "DA-r64\nL=100"]
    p50 = [6.59, 6.65, 6.79]
    bars = ax.bar(algos, p50, color=colors, edgecolor="white", width=0.6)
    for b in bars:
        ax.text(b.get_x() + b.get_width()/2, b.get_height() + 0.1, f"{b.get_height():.1f}ms", 
                ha="center", fontsize=11, fontweight="bold")
    ax.set_title("Bioasq 1M (1024d)\nR@10 ≈ 0.95", fontsize=12, fontweight="bold")
    ax.set_ylim(0, max(p50)*1.3)
    ax.grid(axis="y", alpha=0.3)
    
    fig.suptitle("P50 Latency at Matched Recall — Bottleneck #1: DiskANN Does More Work Per Query", 
                 fontsize=14, fontweight="bold", y=1.02)
    fig.tight_layout()
    fig.savefig(f"{OUTDIR}/03_latency_at_matched_recall.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  → {OUTDIR}/03_latency_at_matched_recall.png")


# ─── Plot 4: r32 vs r64 QPS at same L value ──────────────────────────────────
def plot_04_r32_vs_r64():
    """Show the cost of wider fanout."""
    fig, ax = plt.subplots(figsize=(10, 6))
    
    ds_names = ["Cohere 1M", "Cohere 10M", "Bioasq 1M", "Glove 1M", "GIST 1M"]
    r32_qps = [271, 247, 257, 335, 234]   # all at L=100
    r64_qps = [153, 135, 145, 165, 132]   # all at L=100
    
    x = np.arange(len(ds_names))
    w = 0.35
    bars1 = ax.bar(x - w/2, r32_qps, w, label="DiskANN R=32", color=C_DA32, edgecolor="white")
    bars2 = ax.bar(x + w/2, r64_qps, w, label="DiskANN R=64", color=C_DA64, edgecolor="white")
    
    # Add percentage drop labels
    for i in range(len(ds_names)):
        drop = (r32_qps[i] - r64_qps[i]) / r32_qps[i] * 100
        mid_x = x[i]
        mid_y = max(r32_qps[i], r64_qps[i]) + 10
        ax.text(mid_x, mid_y, f"−{drop:.0f}%", ha="center", fontsize=10, color="red", fontweight="bold")
    
    ax.set_xlabel("Dataset", fontsize=13)
    ax.set_ylabel("QPS at L=100", fontsize=13)
    ax.set_title("Bottleneck #2: Wider Fanout (R=32 → R=64) Costs ~44–51% QPS", fontsize=14, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(ds_names, fontsize=11)
    ax.legend(fontsize=12)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(f"{OUTDIR}/04_r32_vs_r64_qps.png", dpi=150)
    plt.close(fig)
    print(f"  → {OUTDIR}/04_r32_vs_r64_qps.png")


# ─── Plot 5: Concurrency scaling (Round 8 — HNSW vs DA-r64) ─────────────────
def plot_05_concurrency_scaling():
    """HNSW vs DA-r64 QPS across concurrency levels at matched recall."""
    fig, ax = plt.subplots(figsize=(10, 6))
    
    c_levels = [1, 4, 8, 16, 32]
    
    # At R≈0.992 (HNSW ef=100, DA-r64 L=100)
    hnsw_qps = [250, 863, 1732, 3379, 6560]
    da64_qps = [150, 584, 1175, 2289, 3542]
    
    ax.plot(c_levels, hnsw_qps, color=C_HNSW, marker="o", linewidth=2.5, markersize=9,
            label="HNSW ef=100 (R≈0.992)", zorder=3)
    ax.plot(c_levels, da64_qps, color=C_DA64, marker="s", linewidth=2.5, markersize=9,
            label="DA-r64 L=100 (R≈0.993)", zorder=3)
    
    # Add ratio annotations
    for i, c in enumerate(c_levels):
        ratio = hnsw_qps[i] / da64_qps[i]
        mid_y = (hnsw_qps[i] + da64_qps[i]) / 2
        ax.annotate(f"{ratio:.1f}×", xy=(c, mid_y), fontsize=10, fontweight="bold",
                    color="gray", ha="center")
    
    # Perfect linear scaling reference
    ax.plot(c_levels, [250*c for c in c_levels], color="gray", linestyle=":", linewidth=1, alpha=0.5,
            label="Perfect linear scaling")
    
    ax.set_xlabel("Concurrency Level", fontsize=13)
    ax.set_ylabel("QPS", fontsize=13)
    ax.set_title("Concurrency Scaling — HNSW vs DiskANN-r64 at Matched Recall (Round 8, Cohere 1M)", 
                 fontsize=13, fontweight="bold")
    ax.set_xticks(c_levels)
    ax.legend(fontsize=11)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(f"{OUTDIR}/05_concurrency_scaling.png", dpi=150)
    plt.close(fig)
    print(f"  → {OUTDIR}/05_concurrency_scaling.png")


# ─── Plot 6: P50 & P99 inflation under concurrency ──────────────────────────
def plot_06_latency_inflation():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 6))
    
    indexes = ["HNSW\nef=100", "HNSW\nef=200", "DA-r32\nL=100", "DA-r64\nL=100"]
    colors = [C_HNSW, C_HNSW, C_DA32, C_DA64]
    
    p50_inflation = [1.16, 1.16, 1.37, 1.33]
    p99_inflation = [1.71, 1.52, 2.17, 1.60]
    
    bars1 = ax1.bar(indexes, p50_inflation, color=colors, edgecolor="white", width=0.6)
    for b in bars1:
        ax1.text(b.get_x() + b.get_width()/2, b.get_height() + 0.02, f"{b.get_height():.2f}×", 
                ha="center", fontsize=11, fontweight="bold")
    ax1.set_title("P50 Latency Inflation\n(C=1 → C=32)", fontsize=13, fontweight="bold")
    ax1.set_ylabel("Inflation Factor", fontsize=12)
    ax1.axhline(y=1.0, color="gray", linestyle="--", alpha=0.5)
    ax1.set_ylim(0.8, 1.6)
    ax1.grid(axis="y", alpha=0.3)
    
    bars2 = ax2.bar(indexes, p99_inflation, color=colors, edgecolor="white", width=0.6)
    for b in bars2:
        ax2.text(b.get_x() + b.get_width()/2, b.get_height() + 0.03, f"{b.get_height():.2f}×", 
                ha="center", fontsize=11, fontweight="bold")
    ax2.set_title("P99 Latency Inflation\n(C=1 → C=32)", fontsize=13, fontweight="bold")
    ax2.set_ylabel("Inflation Factor", fontsize=12)
    ax2.axhline(y=1.0, color="gray", linestyle="--", alpha=0.5)
    ax2.set_ylim(0.8, 2.5)
    ax2.grid(axis="y", alpha=0.3)
    
    fig.suptitle("Bottleneck #5: PG Buffer Manager Overhead Under Concurrency (Round 8)", 
                 fontsize=14, fontweight="bold", y=1.02)
    fig.tight_layout()
    fig.savefig(f"{OUTDIR}/06_latency_inflation.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  → {OUTDIR}/06_latency_inflation.png")


# ─── Plot 7: DiskANN recall ceiling by dataset ──────────────────────────────
def plot_07_recall_ceiling():
    fig, ax = plt.subplots(figsize=(10, 6))
    
    ds_names = ["Glove\n200d", "Cohere\n768d", "GIST\n960d", "Bioasq\n1024d"]
    hnsw_max  = [0.962, 0.999, 0.996, 0.982]
    da64_max  = [0.960, 0.999, 0.996, 0.987]
    da32_max  = [0.922, 0.995, 0.985, 0.976]
    
    x = np.arange(len(ds_names))
    w = 0.25
    ax.bar(x - w, hnsw_max, w, label="HNSW m=32", color=C_HNSW, edgecolor="white")
    ax.bar(x,     da64_max, w, label="DiskANN R=64", color=C_DA64, edgecolor="white")
    ax.bar(x + w, da32_max, w, label="DiskANN R=32", color=C_DA32, edgecolor="white")
    
    # Highlight the Glove r32 ceiling
    ax.annotate("Ceiling: 0.922\n(cannot reach 0.93)", 
                xy=(0 + w, 0.922), xytext=(0.8, 0.91),
                arrowprops=dict(arrowstyle="->", color="red", lw=1.5),
                fontsize=10, color="red", fontweight="bold")
    
    # Add value labels
    for i in range(len(ds_names)):
        ax.text(x[i] - w, hnsw_max[i] + 0.002, f"{hnsw_max[i]:.3f}", ha="center", fontsize=8)
        ax.text(x[i], da64_max[i] + 0.002, f"{da64_max[i]:.3f}", ha="center", fontsize=8)
        ax.text(x[i] + w, da32_max[i] + 0.002, f"{da32_max[i]:.3f}", ha="center", fontsize=8)
    
    ax.set_xlabel("Dataset", fontsize=13)
    ax.set_ylabel("Maximum Recall@10 Achieved", fontsize=13)
    ax.set_title("Bottleneck #4: DiskANN-r32 Recall Ceiling by Dataset", fontsize=14, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(ds_names, fontsize=12)
    ax.legend(fontsize=11)
    ax.set_ylim(0.90, 1.005)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(f"{OUTDIR}/07_recall_ceiling.png", dpi=150)
    plt.close(fig)
    print(f"  → {OUTDIR}/07_recall_ceiling.png")


# ─── Plot 8: Build time & index size cross-dataset ──────────────────────────
def plot_08_build_and_size():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
    
    ds_names = ["Glove\n200d", "Cohere\n768d", "GIST\n960d", "Bioasq\n1024d"]
    
    # Build times (seconds)
    hnsw_time = [174, 268, 356, 267]
    da32_time = [202, 291, 296, 302]
    da64_time = [378, 457, 452, 500]
    
    x = np.arange(len(ds_names))
    w = 0.25
    ax1.bar(x - w, hnsw_time, w, label="HNSW m=32", color=C_HNSW, edgecolor="white")
    ax1.bar(x,     da32_time, w, label="DA R=32", color=C_DA32, edgecolor="white")
    ax1.bar(x + w, da64_time, w, label="DA R=64", color=C_DA64, edgecolor="white")
    ax1.set_ylabel("Build Time (seconds)", fontsize=12)
    ax1.set_title("Index Build Time (1M vectors)", fontsize=13, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels(ds_names, fontsize=11)
    ax1.legend(fontsize=10)
    ax1.grid(axis="y", alpha=0.3)
    
    # Index sizes (GB)
    hnsw_size = [1.3, 3.8, 7.5, 7.6]
    da32_size = [0.955, 4.0, 4.0, 7.8]
    da64_size = [1.1, 4.2, 4.2, 8.0]
    
    ax2.bar(x - w, hnsw_size, w, label="HNSW m=32", color=C_HNSW, edgecolor="white")
    ax2.bar(x,     da32_size, w, label="DA R=32", color=C_DA32, edgecolor="white")
    ax2.bar(x + w, da64_size, w, label="DA R=64", color=C_DA64, edgecolor="white")
    ax2.set_ylabel("Index Size (GB)", fontsize=12)
    ax2.set_title("Index Size (1M vectors)", fontsize=13, fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels(ds_names, fontsize=11)
    ax2.legend(fontsize=10)
    ax2.grid(axis="y", alpha=0.3)
    
    # Highlight GIST size difference
    ax2.annotate("47% smaller\nthan HNSW", 
                xy=(2, 4.2), xytext=(2.7, 6.0),
                arrowprops=dict(arrowstyle="->", color="green", lw=1.5),
                fontsize=10, color="green", fontweight="bold")
    
    fig.suptitle("Build Time & Index Size Across All Datasets", fontsize=14, fontweight="bold")
    fig.tight_layout()
    fig.savefig(f"{OUTDIR}/08_build_and_size.png", dpi=150)
    plt.close(fig)
    print(f"  → {OUTDIR}/08_build_and_size.png")


# ─── Run all ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print(f"Generating bottleneck analysis plots → {OUTDIR}/\n")
    plot_01_cross_dataset_recall_qps()
    plot_02_advantage_vs_dimension()
    plot_03_latency_comparison()
    plot_04_r32_vs_r64()
    plot_05_concurrency_scaling()
    plot_06_latency_inflation()
    plot_07_recall_ceiling()
    plot_08_build_and_size()
    print(f"\nAll 8 plots saved to {OUTDIR}/")
