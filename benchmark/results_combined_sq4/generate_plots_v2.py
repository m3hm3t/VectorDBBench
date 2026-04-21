#!/usr/bin/env python3
"""v2 plots: HNSW (yellow) vs DiskANN SQ4 best (green), Pareto frontier only.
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

SUITE_LABEL = "DiskANN SQ4"
SUITE_TITLE = "HNSW vs DiskANN SQ4 (prefetch ON)"

# ── raw data ─────────────────────────────────────────────────────────────

# HNSW M=32 (serial) -- from results_hnsw_baseline
HNSW_RECALL = [0.8972, 0.9437, 0.9777, 0.9872, 0.9923, 0.9944, 0.9972, 0.9980, 0.9985, 0.9989]
HNSW_QPS    = [1177.1, 871.1,  583.4,  420.0,  290.4,  232.0,  158.8,  125.9,  84.0,   67.2]
HNSW_P50    = [0.822,  1.133,  1.721,  2.415,  3.486,  4.357,  6.411,  8.036,  12.183, 15.200]
HNSW_P99    = [1.363,  1.719,  2.493,  3.271,  4.735,  5.870,  8.553,  10.848, 16.177, 20.238]

# HNSW M=32 (concurrent C=32)
HNSW_C32_RECALL = [0.8973, 0.9439, 0.9778, 0.9873, 0.9923, 0.9944, 0.9972, 0.9981, 0.9986, 0.9990]
HNSW_C32_QPS    = [12027.1, 11777.2, 11097.8, 9774.6, 7215.0, 5813.0, 4080.5, 3358.5, 2263.8, 1806.9]

# DiskANN R=32 SQ4 (serial) -- filtered to recall >= 0.90
R32_RECALL = [0.9108, 0.9345, 0.9632, 0.9741, 0.9808, 0.9886, 0.9926, 0.9951, 0.9966]
R32_QPS    = [942.7,  785.5,  588.5,  466.3,  396.1,  298.9,  240.6,  172.3,  135.8]
R32_P50    = [1.043,  1.259,  1.656,  2.152,  2.543,  3.365,  4.182,  5.838,  7.443]
R32_P99    = [1.356,  1.603,  1.998,  2.504,  2.927,  3.865,  4.852,  6.825,  8.654]

# DiskANN R=64 SQ4 (serial) -- filtered to recall >= 0.90
R64_RECALL = [0.9543, 0.9713, 0.9848, 0.9904, 0.9929, 0.9966, 0.9981, 0.9989, 0.9991]
R64_QPS    = [688.9,  603.4,  445.2,  337.9,  268.4,  196.6,  156.0,  109.7,  87.1]
R64_P50    = [1.430,  1.656,  2.253,  2.979,  3.742,  5.116,  6.455,  9.182,  11.609]
R64_P99    = [1.971,  2.101,  2.775,  3.617,  4.506,  6.288,  7.858,  11.591, 14.263]

# DiskANN R=32 SQ4 (concurrent C=32) -- filtered to recall >= 0.90
R32_C32_RECALL = [0.9111, 0.9347, 0.9633, 0.9742, 0.9809, 0.9887, 0.9926, 0.9952, 0.9966]
R32_C32_QPS    = [11355.5, 10930.3, 10369.5, 9154.5, 8165.3, 6629.8, 5543.2, 3876.9, 2905.5]

# DiskANN R=64 SQ4 (concurrent C=32) -- filtered to recall >= 0.90
R64_C32_RECALL = [0.9543, 0.9713, 0.9848, 0.9905, 0.9930, 0.9969, 0.9982, 0.9990, 0.9991]
R64_C32_QPS    = [10790.5, 10443.2, 8943.7, 7604.7, 6539.9, 4946.5, 3939.9, 2662.8, 2034.8]

# Build metrics (best DiskANN = R=32 SQ4, faster build, smaller index)
HNSW_BUILD_S   = 254.9;   HNSW_SIZE_GB   = 3906.0 / 1024  # 3.81 GB
R32_BUILD_S    = 140.9;   R32_SIZE_GB    = 710.5 / 1024    # 0.69 GB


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


# ── compute "best DiskANN SQ4" envelopes ────────────────────────────────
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
