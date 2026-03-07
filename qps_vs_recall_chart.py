#!/usr/bin/env python3
"""Generate QPS vs Recall scatter plots with Pareto frontiers for HNSW vs DiskANN benchmarks."""

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np

# ──────────────────────────────────────────────
# Data points: (label, recall, qps, algorithm)
# Grouped by environment for fair comparison
# ──────────────────────────────────────────────

# 10M vectors, E64s, Tuned — production-relevant
data_10m = [
    ("HNSW m=32 ef=256",          0.9957, 2637, "HNSW"),
    ("DiskANN R=64 L=100",        0.9889, 3373, "DiskANN"),
    ("DiskANN R=32 L=100",        0.9671, 6000, "DiskANN"),
    ("DiskANN R=64 rerank",       0.9937,  808, "DiskANN"),
]

# 1M vectors, E64s, Fully Tuned — best configs
data_1m_e64 = [
    ("HNSW m=32 ef=256",          0.9979, 3073, "HNSW"),
    ("DiskANN R=64 L=100",        0.9893, 3863, "DiskANN"),
    ("DiskANN R=32 L=200",        0.9910, 3910, "DiskANN"),
]

# 1M vectors, E32s, Tuned — parameter sensitivity
data_1m_e32 = [
    ("HNSW m=32 ef=256",          0.9980, 1966, "HNSW"),  # avg of 1933/1998
    ("DiskANN R=64 L=100",        0.9903, 2699, "DiskANN"),
    ("DiskANN R=32 L=100",        0.9779, 4634, "DiskANN"),
]

# All points combined (normalized by environment for the combined view)
# We'll create per-environment plots + one combined

HNSW_COLOR = "#2176FF"   # blue
DISKANN_COLOR = "#FF6B35" # orange
PARETO_COLOR = "#33A02C"  # green


def compute_pareto_frontier(points):
    """
    Given list of (recall, qps) tuples, return the Pareto-optimal points.
    A point is Pareto-optimal if no other point has BOTH higher recall AND higher QPS.
    We sort by recall descending, then keep points with increasing QPS.
    """
    # Sort by recall descending
    sorted_pts = sorted(points, key=lambda p: -p[0])
    frontier = [sorted_pts[0]]
    max_qps = sorted_pts[0][1]
    for recall, qps in sorted_pts[1:]:
        if qps > max_qps:
            frontier.append((recall, qps))
            max_qps = qps
    # Sort frontier by recall for drawing
    frontier.sort(key=lambda p: p[0])
    return frontier


def plot_qps_vs_recall(ax, data, title, show_legend=True):
    """Plot QPS vs Recall scatter with Pareto frontier on given axes."""
    # Separate by algorithm
    hnsw_pts = [(r, q, lbl) for lbl, r, q, algo in data if algo == "HNSW"]
    diskann_pts = [(r, q, lbl) for lbl, r, q, algo in data if algo == "DiskANN"]

    # Plot points
    for r, q, lbl in hnsw_pts:
        ax.scatter(r, q, c=HNSW_COLOR, s=120, zorder=5, edgecolors='black', linewidth=0.5, marker='s')
        ax.annotate(lbl, (r, q), textcoords="offset points", xytext=(8, 8),
                    fontsize=7.5, color=HNSW_COLOR, fontweight='bold',
                    bbox=dict(boxstyle='round,pad=0.2', fc='white', ec=HNSW_COLOR, alpha=0.8))

    for r, q, lbl in diskann_pts:
        ax.scatter(r, q, c=DISKANN_COLOR, s=120, zorder=5, edgecolors='black', linewidth=0.5, marker='o')
        ax.annotate(lbl, (r, q), textcoords="offset points", xytext=(8, -12),
                    fontsize=7.5, color=DISKANN_COLOR, fontweight='bold',
                    bbox=dict(boxstyle='round,pad=0.2', fc='white', ec=DISKANN_COLOR, alpha=0.8))

    # Compute and draw Pareto frontier (across ALL algorithms)
    all_pts = [(r, q) for _, r, q, _ in data]
    frontier = compute_pareto_frontier(all_pts)
    if len(frontier) > 1:
        fr, fq = zip(*frontier)
        ax.plot(fr, fq, '--', color=PARETO_COLOR, linewidth=2.0, alpha=0.7, zorder=3, label='Pareto frontier')

    # Mark dominated points with an X
    frontier_set = set(frontier)
    for _, r, q, algo in data:
        if (r, q) not in frontier_set:
            ax.scatter(r, q, marker='x', c='red', s=60, zorder=6, linewidths=1.5)

    ax.set_xlabel("Recall@10", fontsize=11, fontweight='bold')
    ax.set_ylabel("Peak QPS", fontsize=11, fontweight='bold')
    ax.set_title(title, fontsize=12, fontweight='bold', pad=10)
    ax.grid(True, alpha=0.3, linestyle='--')
    ax.xaxis.set_major_formatter(mticker.PercentFormatter(1.0, decimals=1))

    if show_legend:
        from matplotlib.lines import Line2D
        legend_elements = [
            Line2D([0], [0], marker='s', color='w', markerfacecolor=HNSW_COLOR,
                   markersize=10, label='HNSW (pgvector)', markeredgecolor='black', markeredgewidth=0.5),
            Line2D([0], [0], marker='o', color='w', markerfacecolor=DISKANN_COLOR,
                   markersize=10, label='DiskANN (pg_diskann)', markeredgecolor='black', markeredgewidth=0.5),
            Line2D([0], [0], linestyle='--', color=PARETO_COLOR, linewidth=2,
                   label='Pareto frontier'),
            Line2D([0], [0], marker='x', color='red', linewidth=0, markersize=8,
                   label='Dominated (below frontier)'),
        ]
        ax.legend(handles=legend_elements, loc='upper left', fontsize=8, framealpha=0.9)


# ──────────────────────────────────────────────
# Figure 1: Three-panel chart (one per environment)
# ──────────────────────────────────────────────
fig, axes = plt.subplots(1, 3, figsize=(18, 6))
fig.suptitle("QPS vs Recall — HNSW vs DiskANN Pareto Frontier Analysis",
             fontsize=14, fontweight='bold', y=1.02)

plot_qps_vs_recall(axes[0], data_10m, "10M Vectors — E64s (Production Scale)")
plot_qps_vs_recall(axes[1], data_1m_e64, "1M Vectors — E64s (Best Configs)")
plot_qps_vs_recall(axes[2], data_1m_e32, "1M Vectors — E32s (Parameter Sensitivity)")

# Add "upper-right = better" annotation
for ax in axes:
    ax.annotate("← better recall\n↑ better QPS", xy=(0.02, 0.96), xycoords='axes fraction',
                fontsize=7, color='gray', va='top', ha='left',
                bbox=dict(boxstyle='round', fc='lightyellow', ec='gray', alpha=0.8))

plt.tight_layout()
plt.savefig("/root/VectorDBBench/qps_vs_recall_3panel.png", dpi=150, bbox_inches='tight',
            facecolor='white', edgecolor='none')
print("Saved: qps_vs_recall_3panel.png")


# ──────────────────────────────────────────────
# Figure 2: Single combined chart (10M focus — production-relevant)
# ──────────────────────────────────────────────
fig2, ax2 = plt.subplots(figsize=(10, 7))
plot_qps_vs_recall(ax2, data_10m, "QPS vs Recall@10 — 10M Vectors, E64s (Production Scale)")

# Add shaded regions
ax2.axhspan(0, 2637, xmin=0, xmax=1, alpha=0.04, color=HNSW_COLOR)
ax2.axhspan(2637, 7000, xmin=0, xmax=1, alpha=0.04, color=DISKANN_COLOR)
ax2.axhline(y=2637, color='gray', linestyle=':', alpha=0.4, linewidth=1)
ax2.text(0.965, 2700, "HNSW baseline QPS", fontsize=8, color='gray', ha='left', va='bottom')

ax2.set_ylim(0, 7000)
ax2.set_xlim(0.960, 1.001)

plt.tight_layout()
plt.savefig("/root/VectorDBBench/qps_vs_recall_10m.png", dpi=150, bbox_inches='tight',
            facecolor='white', edgecolor='none')
print("Saved: qps_vs_recall_10m.png")


# ──────────────────────────────────────────────
# Figure 3: All data points on one chart with environment markers
# ──────────────────────────────────────────────
fig3, ax3 = plt.subplots(figsize=(12, 8))

all_data = [
    # 10M
    ("HNSW m=32 ef=256 [10M]",       0.9957, 2637, "HNSW", "10M"),
    ("DiskANN R=64 L=100 [10M]",     0.9889, 3373, "DiskANN", "10M"),
    ("DiskANN R=32 L=100 [10M]",     0.9671, 6000, "DiskANN", "10M"),
    ("DiskANN R=64 rerank [10M]",    0.9937,  808, "DiskANN", "10M"),
    # 1M E64s
    ("HNSW m=32 ef=256 [1M E64]",    0.9979, 3073, "HNSW", "1M-E64"),
    ("DiskANN R=64 L=100 [1M E64]",  0.9893, 3863, "DiskANN", "1M-E64"),
    ("DiskANN R=32 L=200 [1M E64]",  0.9910, 3910, "DiskANN", "1M-E64"),
    # 1M E32s
    ("HNSW m=32 ef=256 [1M E32]",    0.9980, 1966, "HNSW", "1M-E32"),
    ("DiskANN R=64 L=100 [1M E32]",  0.9903, 2699, "DiskANN", "1M-E32"),
    ("DiskANN R=32 L=100 [1M E32]",  0.9779, 4634, "DiskANN", "1M-E32"),
]

env_markers = {"10M": "D", "1M-E64": "o", "1M-E32": "^"}
env_sizes = {"10M": 140, "1M-E64": 120, "1M-E32": 100}

for lbl, r, q, algo, env in all_data:
    color = HNSW_COLOR if algo == "HNSW" else DISKANN_COLOR
    marker = env_markers[env]
    size = env_sizes[env]
    ax3.scatter(r, q, c=color, s=size, zorder=5, edgecolors='black',
                linewidth=0.5, marker=marker)
    # Shorter labels for readability
    short = lbl.split(" [")[0]
    offset_y = 10 if algo == "HNSW" else -14
    ax3.annotate(short, (r, q), textcoords="offset points", xytext=(8, offset_y),
                fontsize=6.5, color=color, fontweight='bold',
                bbox=dict(boxstyle='round,pad=0.2', fc='white', ec=color, alpha=0.7))

ax3.set_xlabel("Recall@10", fontsize=11, fontweight='bold')
ax3.set_ylabel("Peak QPS", fontsize=11, fontweight='bold')
ax3.set_title("QPS vs Recall — All Benchmark Configurations\n(Higher & Further Right = Better)",
              fontsize=13, fontweight='bold')
ax3.grid(True, alpha=0.3, linestyle='--')
ax3.xaxis.set_major_formatter(mticker.PercentFormatter(1.0, decimals=1))

from matplotlib.lines import Line2D
legend_elements = [
    Line2D([0], [0], marker='s', color='w', markerfacecolor=HNSW_COLOR,
           markersize=10, label='HNSW (pgvector)', markeredgecolor='black', markeredgewidth=0.5),
    Line2D([0], [0], marker='o', color='w', markerfacecolor=DISKANN_COLOR,
           markersize=10, label='DiskANN (pg_diskann)', markeredgecolor='black', markeredgewidth=0.5),
    Line2D([0], [0], marker='D', color='gray', linewidth=0, markersize=8, label='10M dataset'),
    Line2D([0], [0], marker='o', color='gray', linewidth=0, markersize=8, label='1M E64s'),
    Line2D([0], [0], marker='^', color='gray', linewidth=0, markersize=8, label='1M E32s'),
]
ax3.legend(handles=legend_elements, loc='upper left', fontsize=9, framealpha=0.9)

plt.tight_layout()
plt.savefig("/root/VectorDBBench/qps_vs_recall_all.png", dpi=150, bbox_inches='tight',
            facecolor='white', edgecolor='none')
print("Saved: qps_vs_recall_all.png")

print("\nAll charts generated successfully.")
