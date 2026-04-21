#!/usr/bin/env python3
"""v2 plots: HNSW (yellow) vs DiskANN SQ4 no-prefetch best (green), Pareto frontier only.
Each plot has a summary header. Combined image generated (no ratio plot)."""

import os
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
PLOTS_DIR = os.path.join(OUT_DIR, "plots")
os.makedirs(PLOTS_DIR, exist_ok=True)

# ── colours ──────────────────────────────────────────────────────────────
CLR_HNSW    = "#d4a017"   # gold / amber
CLR_DISKANN = "#2ca02c"   # green

SUITE_LABEL = "DiskANN SQ4 NP"
SUITE_TITLE = "HNSW vs DiskANN SQ4 (no prefetch)"

# ── raw data ─────────────────────────────────────────────────────────────

# HNSW M=32 (serial) -- from results_hnsw_baseline
HNSW_RECALL = [0.8972, 0.9437, 0.9777, 0.9872, 0.9923, 0.9944, 0.9972, 0.9980, 0.9985, 0.9989]
HNSW_QPS    = [1177.1, 871.1,  583.4,  420.0,  290.4,  232.0,  158.8,  125.9,  84.0,   67.2]
HNSW_P50    = [0.822,  1.133,  1.721,  2.415,  3.486,  4.357,  6.411,  8.036,  12.183, 15.200]
HNSW_P99    = [1.363,  1.719,  2.493,  3.271,  4.735,  5.870,  8.553,  10.848, 16.177, 20.238]

# HNSW M=32 (concurrent C=32)
HNSW_C32_RECALL = [0.8973, 0.9439, 0.9778, 0.9873, 0.9923, 0.9944, 0.9972, 0.9981, 0.9986, 0.9990]
HNSW_C32_QPS    = [12027.1, 11777.2, 11097.8, 9774.6, 7215.0, 5813.0, 4080.5, 3358.5, 2263.8, 1806.9]

# DiskANN R=32 SQ4 no-prefetch (serial) -- filtered to recall >= 0.90
R32_RECALL = [0.9099, 0.9387, 0.9641, 0.9741, 0.9829, 0.9885, 0.9916, 0.9947, 0.9957]
R32_QPS    = [979.2,  805.4,  625.0,  483.3,  384.8,  289.8,  231.7,  167.2,  130.8]
R32_P50    = [1.001,  1.226,  1.595,  2.071,  2.598,  3.466,  4.336,  6.037,  7.698]
R32_P99    = [1.334,  1.542,  1.931,  2.415,  3.107,  3.985,  4.982,  6.887,  8.935]

# DiskANN R=64 SQ4 no-prefetch (serial) -- filtered to recall >= 0.90
R64_RECALL = [0.9545, 0.9701, 0.9854, 0.9906, 0.9928, 0.9965, 0.9981, 0.9988, 0.9989]
R64_QPS    = [765.7,  635.0,  477.2,  369.5,  297.4,  217.9,  174.2,  124.3,  97.0]
R64_P50    = [1.296,  1.568,  2.103,  2.732,  3.377,  4.622,  5.776,  8.158,  10.464]
R64_P99    = [1.646,  1.969,  2.571,  3.280,  4.048,  5.702,  7.169,  10.102, 12.943]

# DiskANN R=32 SQ4 no-prefetch (concurrent C=32) -- filtered to recall >= 0.90
R32_C32_RECALL = [0.9104, 0.9390, 0.9642, 0.9741, 0.9830, 0.9886, 0.9916, 0.9947, 0.9957]
R32_C32_QPS    = [11258.8, 10953.9, 10401.5, 9461.6, 8167.9, 6795.7, 5654.3, 3991.0, 3008.2]

# DiskANN R=64 SQ4 no-prefetch (concurrent C=32) -- filtered to recall >= 0.90
R64_C32_RECALL = [0.9546, 0.9701, 0.9854, 0.9907, 0.9930, 0.9966, 0.9982, 0.9989, 0.9989]
R64_C32_QPS    = [10825.7, 10499.1, 8816.6, 7625.8, 6670.3, 5095.8, 4043.3, 2722.3, 2100.9]

# Build metrics (best DiskANN SQ4 NP = R=32, faster build, smaller index)
HNSW_BUILD_S   = 254.9;   HNSW_SIZE_GB   = 3906.0 / 1024  # 3.81 GB
R32_BUILD_S    = 141.0;   R32_SIZE_GB    = 710.5 / 1024    # 0.69 GB


# ── Pareto frontier helpers ──────────────────────────────────────────────

def pareto_max(recalls, values):
    pts = sorted(zip(recalls, values), key=lambda p: p[0])
    front = []
    best = -float("inf")
    for r, v in reversed(pts):
        if v > best:
            front.append((r, v))
            best = v
    front.reverse()
    return [r for r, v in front], [v for r, v in front]


def pareto_min(recalls, values):
    pts = sorted(zip(recalls, values), key=lambda p: p[0])
    front = []
    best = float("inf")
    for r, v in reversed(pts):
        if v < best:
            front.append((r, v))
            best = v
    front.reverse()
    return [r for r, v in front], [v for r, v in front]


# ── compute "best DiskANN SQ4 NP" envelopes ─────────────────────────────
ALL_DA_RECALL = R32_RECALL + R64_RECALL
ALL_DA_QPS    = R32_QPS    + R64_QPS
ALL_DA_P50    = R32_P50    + R64_P50
ALL_DA_P99    = R32_P99    + R64_P99

BEST_QPS_R,  BEST_QPS_V  = pareto_max(ALL_DA_RECALL, ALL_DA_QPS)
BEST_P50_R,  BEST_P50_V  = pareto_min(ALL_DA_RECALL, ALL_DA_P50)
BEST_P99_R,  BEST_P99_V  = pareto_min(ALL_DA_RECALL, ALL_DA_P99)

ALL_DA_C32_RECALL = R32_C32_RECALL + R64_C32_RECALL
ALL_DA_C32_QPS    = R32_C32_QPS    + R64_C32_QPS
BEST_C32_R, BEST_C32_V = pareto_max(ALL_DA_C32_RECALL, ALL_DA_C32_QPS)


# ── pre-compute summaries at 90% recall ─────────────────────────────────
HNSW_QPS_90    = np.interp(0.90, HNSW_RECALL, HNSW_QPS)
DA_QPS_90      = np.interp(0.90, BEST_QPS_R, BEST_QPS_V)
QPS_RATIO_90   = HNSW_QPS_90 / DA_QPS_90

HNSW_C32_90    = np.interp(0.90, HNSW_C32_RECALL, HNSW_C32_QPS)
DA_C32_90      = np.interp(0.90, BEST_C32_R, BEST_C32_V)
C32_RATIO_90   = HNSW_C32_90 / DA_C32_90

HNSW_P99_90    = np.interp(0.90, HNSW_RECALL, HNSW_P99)
DA_P99_90      = np.interp(0.90, BEST_P99_R, BEST_P99_V)

HNSW_P50_90    = np.interp(0.90, HNSW_RECALL, HNSW_P50)
DA_P50_90      = np.interp(0.90, BEST_P50_R, BEST_P50_V)

BUILD_PCT      = (HNSW_BUILD_S - R32_BUILD_S) / HNSW_BUILD_S * 100
SIZE_PCT       = (HNSW_SIZE_GB - R32_SIZE_GB) / HNSW_SIZE_GB * 100


def save(fig, name):
    path = os.path.join(PLOTS_DIR, name)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  {name}")


# ── 1. Build Metrics ────────────────────────────────────────────────────
def plot_build_metrics():
    labels = ["HNSW M=32", SUITE_LABEL]
    times  = [HNSW_BUILD_S, R32_BUILD_S]
    sizes  = [HNSW_SIZE_GB, R32_SIZE_GB]
    colors = [CLR_HNSW, CLR_DISKANN]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 5.5))

    summary = (f"{SUITE_LABEL} R=32: {BUILD_PCT:.0f}% faster build ({R32_BUILD_S:.0f}s vs {HNSW_BUILD_S:.0f}s), "
               f"{SIZE_PCT:.0f}% smaller index ({R32_SIZE_GB:.2f} GB vs {HNSW_SIZE_GB:.2f} GB)")
    fig.suptitle(f"Build Metrics: {SUITE_TITLE}\n",
                 fontsize=13, fontweight="bold")
    fig.text(0.5, 0.93, summary, ha="center", fontsize=9, style="italic", color="#444444")

    ax1.bar(labels, times, color=colors, edgecolor="white")
    ax1.set_ylabel("Build Time (s)")
    ax1.set_title("Index Build Time")
    ax1.grid(axis="y", alpha=0.3)
    for i, t in enumerate(times):
        ax1.text(i, t + 8, f"{t:.0f}s", ha="center", fontsize=9, fontweight="bold")

    ax2.bar(labels, sizes, color=colors, edgecolor="white")
    ax2.set_ylabel("Index Size (GB)")
    ax2.set_title("Index Size")
    ax2.grid(axis="y", alpha=0.3)
    ax2.set_ylim(0, 5)
    for i, s in enumerate(sizes):
        ax2.text(i, s + 0.06, f"{s:.2f}", ha="center", fontsize=9, fontweight="bold")

    fig.tight_layout(rect=[0, 0, 1, 0.91])
    save(fig, "build_metrics.png")


# ── 2. QPS vs Recall (Serial) ───────────────────────────────────────────
def plot_qps_serial():
    fig, ax = plt.subplots(figsize=(10, 6.5))

    summary = (f"At 90% recall: HNSW {HNSW_QPS_90:.0f} QPS vs {SUITE_LABEL} {DA_QPS_90:.0f} QPS "
               f"(HNSW {QPS_RATIO_90:.2f}x {'faster' if QPS_RATIO_90 > 1 else 'slower'})")
    fig.suptitle(f"Serial QPS vs Recall: {SUITE_TITLE}\n",
                 fontsize=13, fontweight="bold")
    fig.text(0.5, 0.93, summary, ha="center", fontsize=9, style="italic", color="#444444")

    ax.plot(HNSW_RECALL, HNSW_QPS, "o-", color=CLR_HNSW, lw=2.5, ms=8,
            label="HNSW M=32", zorder=3)
    ax.plot(BEST_QPS_R, BEST_QPS_V, "s-", color=CLR_DISKANN, lw=2.5, ms=8,
            label=SUITE_LABEL, zorder=3)

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("QPS (serial, single-threaded)", fontsize=12)
    ax.legend(fontsize=11)
    ax.set_xlim(0.88, 1.001)
    ax.set_ylim(0, 1300)
    ax.xaxis.set_major_locator(ticker.MultipleLocator(0.01))
    ax.xaxis.set_minor_locator(ticker.MultipleLocator(0.005))
    ax.yaxis.set_major_locator(ticker.MultipleLocator(100))
    ax.yaxis.set_minor_locator(ticker.MultipleLocator(50))
    ax.grid(True, which="major", alpha=0.3)
    ax.grid(True, which="minor", alpha=0.12, ls=":")
    ax.tick_params(axis="x", rotation=45, labelsize=8)

    fig.tight_layout(rect=[0, 0, 1, 0.91])
    save(fig, "qps_vs_recall_serial.png")


# ── 3. QPS vs Recall (Concurrent C=32) ──────────────────────────────────
def plot_qps_concurrent():
    fig, ax = plt.subplots(figsize=(10, 6.5))

    summary = (f"At 90% recall: HNSW {HNSW_C32_90:.0f} QPS vs {SUITE_LABEL} {DA_C32_90:.0f} QPS "
               f"(HNSW {C32_RATIO_90:.2f}x {'faster' if C32_RATIO_90 > 1 else 'slower'})")
    fig.suptitle(f"Concurrent QPS vs Recall (C=32): {SUITE_TITLE}\n",
                 fontsize=13, fontweight="bold")
    fig.text(0.5, 0.93, summary, ha="center", fontsize=9, style="italic", color="#444444")

    ax.plot(HNSW_C32_RECALL, HNSW_C32_QPS, "o-", color=CLR_HNSW, lw=2.5, ms=8,
            label="HNSW M=32 (C=32)", zorder=3)
    ax.plot(BEST_C32_R, BEST_C32_V, "s-", color=CLR_DISKANN, lw=2.5, ms=8,
            label=f"{SUITE_LABEL} (C=32)", zorder=3)

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("QPS (32 concurrent clients)", fontsize=12)
    ax.legend(fontsize=11)
    ax.set_xlim(0.88, 1.001)
    ax.xaxis.set_major_locator(ticker.MultipleLocator(0.01))
    ax.xaxis.set_minor_locator(ticker.MultipleLocator(0.005))
    ax.yaxis.set_major_locator(ticker.MultipleLocator(1000))
    ax.yaxis.set_minor_locator(ticker.MultipleLocator(500))
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{x/1000:.0f}K"))
    ax.grid(True, which="major", alpha=0.3)
    ax.grid(True, which="minor", alpha=0.12, ls=":")
    ax.tick_params(axis="x", rotation=45, labelsize=8)

    fig.tight_layout(rect=[0, 0, 1, 0.91])
    save(fig, "qps_vs_recall_concurrent.png")


# ── 4. P99 Latency vs Recall (Serial) ───────────────────────────────────
def plot_p99_serial():
    fig, ax = plt.subplots(figsize=(10, 6.5))

    summary = (f"At 90% recall: HNSW P99={HNSW_P99_90:.1f}ms vs {SUITE_LABEL} P99={DA_P99_90:.1f}ms "
               f"({SUITE_LABEL} {HNSW_P99_90/DA_P99_90:.2f}x {'faster' if DA_P99_90 < HNSW_P99_90 else 'slower'})")
    fig.suptitle(f"P99 Latency vs Recall: {SUITE_TITLE}\n",
                 fontsize=13, fontweight="bold")
    fig.text(0.5, 0.93, summary, ha="center", fontsize=9, style="italic", color="#444444")

    ax.plot(HNSW_RECALL, HNSW_P99, "o-", color=CLR_HNSW, lw=2.5, ms=8,
            label="HNSW M=32", zorder=3)
    ax.plot(BEST_P99_R, BEST_P99_V, "s-", color=CLR_DISKANN, lw=2.5, ms=8,
            label=SUITE_LABEL, zorder=3)

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("P99 Latency (ms)", fontsize=12)
    ax.legend(fontsize=11)
    ax.set_xlim(0.88, 1.001)
    ax.xaxis.set_major_locator(ticker.MultipleLocator(0.01))
    ax.xaxis.set_minor_locator(ticker.MultipleLocator(0.005))
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(ticker.ScalarFormatter())
    ax.yaxis.set_minor_formatter(ticker.NullFormatter())
    ax.grid(True, which="major", alpha=0.3)
    ax.grid(True, which="minor", alpha=0.12, ls=":")
    ax.tick_params(axis="x", rotation=45, labelsize=8)

    fig.tight_layout(rect=[0, 0, 1, 0.91])
    save(fig, "p99_vs_recall_serial.png")


# ── 5. P50 Latency vs Recall (Serial) ───────────────────────────────────
def plot_p50_serial():
    fig, ax = plt.subplots(figsize=(10, 6.5))

    summary = (f"At 90% recall: HNSW P50={HNSW_P50_90:.1f}ms vs {SUITE_LABEL} P50={DA_P50_90:.1f}ms "
               f"({SUITE_LABEL} {HNSW_P50_90/DA_P50_90:.2f}x {'faster' if DA_P50_90 < HNSW_P50_90 else 'slower'})")
    fig.suptitle(f"P50 Latency vs Recall: {SUITE_TITLE}\n",
                 fontsize=13, fontweight="bold")
    fig.text(0.5, 0.93, summary, ha="center", fontsize=9, style="italic", color="#444444")

    ax.plot(HNSW_RECALL, HNSW_P50, "o-", color=CLR_HNSW, lw=2.5, ms=8,
            label="HNSW M=32", zorder=3)
    ax.plot(BEST_P50_R, BEST_P50_V, "s-", color=CLR_DISKANN, lw=2.5, ms=8,
            label=SUITE_LABEL, zorder=3)

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("P50 Latency (ms)", fontsize=12)
    ax.legend(fontsize=11)
    ax.set_xlim(0.88, 1.001)
    ax.xaxis.set_major_locator(ticker.MultipleLocator(0.01))
    ax.xaxis.set_minor_locator(ticker.MultipleLocator(0.005))
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(ticker.ScalarFormatter())
    ax.yaxis.set_minor_formatter(ticker.NullFormatter())
    ax.grid(True, which="major", alpha=0.3)
    ax.grid(True, which="minor", alpha=0.12, ls=":")
    ax.tick_params(axis="x", rotation=45, labelsize=8)

    fig.tight_layout(rect=[0, 0, 1, 0.91])
    save(fig, "p50_vs_recall_serial.png")


# ── 6. Combined summary image ──────────────────────────────────────────
def plot_combined():
    """Load the 5 individual PNGs and tile them into a single combined image."""
    from PIL import Image

    names = [
        "build_metrics.png",
        "qps_vs_recall_serial.png",
        "qps_vs_recall_concurrent.png",
        "p99_vs_recall_serial.png",
        "p50_vs_recall_serial.png",
    ]
    imgs = [Image.open(os.path.join(PLOTS_DIR, n)) for n in names]

    # Layout: 3 rows x 2 cols; last cell empty
    ncols, nrows = 2, 3
    cell_w = max(im.width for im in imgs)
    cell_h = max(im.height for im in imgs)

    canvas_w = cell_w * ncols
    canvas_h = cell_h * nrows
    canvas = Image.new("RGB", (canvas_w, canvas_h), "white")

    for idx, im in enumerate(imgs):
        r, c = divmod(idx, ncols)
        x = c * cell_w + (cell_w - im.width) // 2
        y = r * cell_h + (cell_h - im.height) // 2
        canvas.paste(im, (x, y))

    out = os.path.join(PLOTS_DIR, "all_plots.png")
    canvas.save(out, dpi=(150, 150))
    print(f"  all_plots.png ({canvas_w}x{canvas_h})")


# ── main ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print(f"Generating plots ({SUITE_TITLE})...")
    print(f"  Best {SUITE_LABEL} serial QPS frontier: {len(BEST_QPS_R)} points")
    print(f"  Best {SUITE_LABEL} serial P99 frontier: {len(BEST_P99_R)} points")
    print(f"  Best {SUITE_LABEL} C=32 QPS frontier:   {len(BEST_C32_R)} points")
    print()
    plot_build_metrics()
    plot_qps_serial()
    plot_qps_concurrent()
    plot_p99_serial()
    plot_p50_serial()
    plot_combined()
    print(f"\nDone. 5 plots + combined saved to {PLOTS_DIR}/")
