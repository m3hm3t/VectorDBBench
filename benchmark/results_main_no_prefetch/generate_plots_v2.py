#!/usr/bin/env python3
"""v2 plots: HNSW (yellow) vs DiskANN best (green), Pareto frontier only."""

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

# ── raw data ─────────────────────────────────────────────────────────────

# HNSW M=32 (serial)
HNSW_RECALL = [0.897, 0.944, 0.978, 0.987, 0.992, 0.994, 0.997, 0.998, 0.999, 0.999]
HNSW_QPS    = [1177,  871,   583,   420,   290,   232,   159,   126,   84,    67]
HNSW_P50    = [0.822, 1.133, 1.721, 2.415, 3.486, 4.357, 6.411, 8.036, 12.183, 15.200]
HNSW_P99    = [1.363, 1.719, 2.493, 3.271, 4.735, 5.870, 8.553, 10.848, 16.177, 20.238]

# HNSW M=32 (concurrent C=32)
HNSW_C32_RECALL = [0.897, 0.944, 0.978, 0.987, 0.992, 0.994, 0.997, 0.998, 0.999, 0.999]
HNSW_C32_QPS    = [12027, 11777, 11098, 9775,  7215,  5813,  4081,  3359,  2264,  1807]

# DiskANN R=32 prefetch OFF (serial)
R32_RECALL = [0.890, 0.929, 0.950, 0.966, 0.976, 0.983, 0.990, 0.992, 0.995, 0.996]
R32_QPS    = [1005,  831,   675,   533,   407,   325,   233,   181,   118,   83]
R32_P50    = [0.965, 1.182, 1.461, 1.868, 2.471, 3.113, 4.347, 5.568, 8.533, 12.159]
R32_P99    = [1.45,  1.74,  2.17,  2.55,  3.15,  3.94,  5.52,  7.33,  12.02, 17.32]

# DiskANN R=64 prefetch OFF (serial)
R64_RECALL = [0.943, 0.970, 0.981, 0.989, 0.992, 0.993, 0.997, 0.997, 0.999, 0.999]
R64_QPS    = [650,   525,   431,   319,   237,   186,   124,   90,    55,    38]
R64_P50    = [1.510, 1.888, 2.312, 3.130, 4.227, 5.386, 7.992, 11.049, 18.230, 26.566]
R64_P99    = [2.22,  2.73,  3.23,  4.28,  5.79,  7.66,  12.30, 17.23, 29.48, 43.22]

# DiskANN R=32 prefetch OFF (concurrent C=32)
R32_C32_RECALL = [0.890, 0.929, 0.950, 0.966, 0.976, 0.983, 0.990, 0.992, 0.995, 0.996]
R32_C32_QPS    = [11234, 11069, 10736, 9763,  8641,  6954,  5449,  4107,  2600,  1787]

# DiskANN R=64 prefetch OFF (concurrent C=32)
R64_C32_RECALL = [0.944, 0.970, 0.981, 0.989, 0.992, 0.993, 0.997, 0.997, 0.999, 0.999]
R64_C32_QPS    = [11051, 10107, 9042,  7024,  5649,  4228,  2764,  1923,  1140,  757]

# Build metrics
HNSW_BUILD_S   = 254.9;  HNSW_SIZE_GB   = 3.81
R32_BUILD_S    = 286.4;  R32_SIZE_GB    = 3.98
R64_BUILD_S    = 443.4;  R64_SIZE_GB    = 4.15


# ── Pareto frontier helpers ──────────────────────────────────────────────

def pareto_max(recalls, values):
    """Pareto frontier maximising both recall and value (e.g. QPS).
    Returns (recall_list, value_list) sorted by recall ascending."""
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
    """Pareto frontier maximising recall while minimising value (e.g. latency).
    Returns (recall_list, value_list) sorted by recall ascending."""
    pts = sorted(zip(recalls, values), key=lambda p: p[0])
    front = []
    best = float("inf")
    for r, v in reversed(pts):
        if v < best:
            front.append((r, v))
            best = v
    front.reverse()
    return [r for r, v in front], [v for r, v in front]


# ── compute "best DiskANN" envelopes ────────────────────────────────────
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


def save(fig, name):
    path = os.path.join(PLOTS_DIR, name)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  {name}")


# ── 1. Build Metrics ────────────────────────────────────────────────────
def plot_build_metrics():
    # Best DiskANN = R=32 (faster build, smaller index)
    labels = ["HNSW M=32", "DiskANN"]
    times  = [HNSW_BUILD_S, R32_BUILD_S]
    sizes  = [HNSW_SIZE_GB, R32_SIZE_GB]
    colors = [CLR_HNSW, CLR_DISKANN]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4.5))

    ax1.bar(labels, times, color=colors, edgecolor="white")
    ax1.set_ylabel("Build Time (s)")
    ax1.set_title("Index Build Time")
    ax1.grid(axis="y", alpha=0.3)
    for i, t in enumerate(times):
        ax1.text(i, t + 8, f"{t:.0f}s", ha="center", fontsize=9, fontweight="bold")
    # Summary
    pct = (R32_BUILD_S - HNSW_BUILD_S) / HNSW_BUILD_S * 100
    ax1.text(0.5, 0.02, f"DiskANN builds {pct:.0f}% slower",
             transform=ax1.transAxes, ha="center", fontsize=9,
             style="italic", color="#555555",
             bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#cccccc", alpha=0.9))

    ax2.bar(labels, sizes, color=colors, edgecolor="white")
    ax2.set_ylabel("Index Size (GB)")
    ax2.set_title("Index Size")
    ax2.grid(axis="y", alpha=0.3)
    ax2.set_ylim(0, 5)
    for i, s in enumerate(sizes):
        ax2.text(i, s + 0.06, f"{s:.2f}", ha="center", fontsize=9, fontweight="bold")
    pct_s = (R32_SIZE_GB - HNSW_SIZE_GB) / HNSW_SIZE_GB * 100
    ax2.text(0.5, 0.02, f"DiskANN index {pct_s:.0f}% larger",
             transform=ax2.transAxes, ha="center", fontsize=9,
             style="italic", color="#555555",
             bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#cccccc", alpha=0.9))

    fig.suptitle("Build Metrics: HNSW vs DiskANN (prefetch OFF)",
                 fontsize=13, fontweight="bold")
    fig.tight_layout()
    save(fig, "build_metrics.png")


# ── 2. QPS vs Recall (Serial) ───────────────────────────────────────────
def plot_qps_serial():
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(HNSW_RECALL, HNSW_QPS, "o-", color=CLR_HNSW, lw=2.5, ms=8,
            label="HNSW M=32", zorder=3)
    ax.plot(BEST_QPS_R, BEST_QPS_V, "s-", color=CLR_DISKANN, lw=2.5, ms=8,
            label="DiskANN", zorder=3)

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("QPS (serial, single-threaded)", fontsize=12)
    ax.set_title("Serial QPS vs Recall: HNSW vs DiskANN",
                 fontsize=13, fontweight="bold")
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
    # Summary
    hnsw_mid = np.interp(0.90, HNSW_RECALL, HNSW_QPS)
    da_mid   = np.interp(0.90, BEST_QPS_R, BEST_QPS_V)
    ratio = hnsw_mid / da_mid
    ax.text(0.98, 0.97, f"At 90% recall: HNSW {ratio:.1f}x faster",
            transform=ax.transAxes, ha="right", va="top", fontsize=10,
            bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#cccccc", alpha=0.9))
    save(fig, "qps_vs_recall_serial.png")


# ── 3. QPS vs Recall (Concurrent C=32) ──────────────────────────────────
def plot_qps_concurrent():
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(HNSW_C32_RECALL, HNSW_C32_QPS, "o-", color=CLR_HNSW, lw=2.5, ms=8,
            label="HNSW M=32 (C=32)", zorder=3)
    ax.plot(BEST_C32_R, BEST_C32_V, "s-", color=CLR_DISKANN, lw=2.5, ms=8,
            label="DiskANN (C=32)", zorder=3)

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("QPS (32 concurrent clients)", fontsize=12)
    ax.set_title("Concurrent QPS vs Recall (C=32): HNSW vs DiskANN",
                 fontsize=13, fontweight="bold")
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
    # Summary
    hnsw_mid = np.interp(0.90, HNSW_C32_RECALL, HNSW_C32_QPS)
    da_mid   = np.interp(0.90, BEST_C32_R, BEST_C32_V)
    ratio = hnsw_mid / da_mid
    ax.text(0.98, 0.97, f"At 90% recall: HNSW {ratio:.1f}x faster\n"
            f"Gap narrows at low recall (<95%)",
            transform=ax.transAxes, ha="right", va="top", fontsize=10,
            bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#cccccc", alpha=0.9))
    save(fig, "qps_vs_recall_concurrent.png")


# ── 4. P99 Latency vs Recall (Serial) ───────────────────────────────────
def plot_p99_serial():
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(HNSW_RECALL, HNSW_P99, "o-", color=CLR_HNSW, lw=2.5, ms=8,
            label="HNSW M=32", zorder=3)
    ax.plot(BEST_P99_R, BEST_P99_V, "s-", color=CLR_DISKANN, lw=2.5, ms=8,
            label="DiskANN", zorder=3)

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("P99 Latency (ms)", fontsize=12)
    ax.set_title("P99 Latency vs Recall: HNSW vs DiskANN",
                 fontsize=13, fontweight="bold")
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
    # Summary
    hnsw_p99_at90 = np.interp(0.90, HNSW_RECALL, HNSW_P99)
    da_p99_at90   = np.interp(0.90, BEST_P99_R, BEST_P99_V)
    ax.text(0.98, 0.05, f"At 90% recall: HNSW P99={hnsw_p99_at90:.1f}ms, "
            f"DiskANN P99={da_p99_at90:.1f}ms",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=10,
            bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#cccccc", alpha=0.9))
    save(fig, "p99_vs_recall_serial.png")


# ── 5. P50 Latency vs Recall (Serial) ───────────────────────────────────
def plot_p50_serial():
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(HNSW_RECALL, HNSW_P50, "o-", color=CLR_HNSW, lw=2.5, ms=8,
            label="HNSW M=32", zorder=3)
    ax.plot(BEST_P50_R, BEST_P50_V, "s-", color=CLR_DISKANN, lw=2.5, ms=8,
            label="DiskANN", zorder=3)

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("P50 Latency (ms)", fontsize=12)
    ax.set_title("P50 Latency vs Recall: HNSW vs DiskANN",
                 fontsize=13, fontweight="bold")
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
    # Summary
    hnsw_p50_at90 = np.interp(0.90, HNSW_RECALL, HNSW_P50)
    da_p50_at90   = np.interp(0.90, BEST_P50_R, BEST_P50_V)
    ax.text(0.98, 0.05, f"At 90% recall: HNSW P50={hnsw_p50_at90:.1f}ms, "
            f"DiskANN P50={da_p50_at90:.1f}ms",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=10,
            bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#cccccc", alpha=0.9))
    save(fig, "p50_vs_recall_serial.png")


# ── 6. HNSW / DiskANN throughput ratio (serial + concurrent) ────────────
def plot_hnsw_ratio():
    # Compute ratio at matched recall points by interpolating both curves
    common_recalls = np.linspace(0.89, 0.997, 50)

    hnsw_qps_interp = np.interp(common_recalls, HNSW_RECALL, HNSW_QPS)
    da_qps_interp   = np.interp(common_recalls, BEST_QPS_R, BEST_QPS_V)
    ratio_serial = hnsw_qps_interp / da_qps_interp

    hnsw_c32_interp = np.interp(common_recalls, HNSW_C32_RECALL, HNSW_C32_QPS)
    da_c32_interp   = np.interp(common_recalls, BEST_C32_R, BEST_C32_V)
    ratio_conc = hnsw_c32_interp / da_c32_interp

    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.plot(common_recalls, ratio_serial, "o-", color=CLR_HNSW, lw=2.5, ms=6,
            label="Serial", zorder=3)
    ax.plot(common_recalls, ratio_conc, "s--", color=CLR_HNSW, lw=2, ms=6,
            alpha=0.7, label="Concurrent (C=32)", zorder=3)
    ax.axhline(1.0, color="gray", ls="--", lw=1, alpha=0.5)
    ax.fill_between(common_recalls, 1.0, ratio_serial,
                    where=(ratio_serial > 1), alpha=0.10, color=CLR_HNSW)
    ax.fill_between(common_recalls, 1.0, ratio_serial,
                    where=(ratio_serial < 1), alpha=0.10, color=CLR_DISKANN)

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("HNSW / DiskANN QPS ratio", fontsize=12)
    ax.set_title("HNSW Throughput Advantage over DiskANN\n(>1.0 = HNSW faster)",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=11)
    ax.set_xlim(0.88, 1.001)
    ax.xaxis.set_major_locator(ticker.MultipleLocator(0.01))
    ax.xaxis.set_minor_locator(ticker.MultipleLocator(0.005))
    ax.yaxis.set_minor_locator(ticker.AutoMinorLocator(2))
    ax.grid(True, which="major", alpha=0.3)
    ax.grid(True, which="minor", alpha=0.12, ls=":")
    ax.tick_params(axis="x", rotation=45, labelsize=8)
    # Summary
    avg_serial = float(np.mean(ratio_serial))
    avg_conc   = float(np.mean(ratio_conc))
    ax.text(0.98, 0.97, f"Avg ratio: serial {avg_serial:.2f}x, conc. {avg_conc:.2f}x\n"
            f"HNSW leads across all recall levels",
            transform=ax.transAxes, ha="right", va="top", fontsize=10,
            bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#cccccc", alpha=0.9))
    save(fig, "hnsw_advantage_ratio.png")


# ── main ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Generating v2 plots...")
    print(f"  Best DiskANN serial QPS frontier: {len(BEST_QPS_R)} points")
    print(f"  Best DiskANN serial P99 frontier: {len(BEST_P99_R)} points")
    print(f"  Best DiskANN C=32 QPS frontier:   {len(BEST_C32_R)} points")
    print()
    plot_build_metrics()
    plot_qps_serial()
    plot_qps_concurrent()
    plot_p99_serial()
    plot_p50_serial()
    plot_hnsw_ratio()
    print(f"\nDone. 6 plots saved to {PLOTS_DIR}/")
