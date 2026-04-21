#!/usr/bin/env python3
"""Generate plots for HNSW vs DiskANN Baseline vs perf_opt_1 comparison.

Data sources:
  - HNSW M=32: benchmark/results_hnsw_baseline/cohere_medium_1m/benchmark_results.json
  - DiskANN baseline (main, prefetch ON): benchmark/results_main_baseline_v2/cohere_medium_1m/benchmark_results.json
  - DiskANN perf_opt_1: benchmark/results_perf_opt_1_v2/cohere_medium_1m/benchmark_results.json
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PLOTS_DIR  = os.path.join(SCRIPT_DIR, "plots")
os.makedirs(PLOTS_DIR, exist_ok=True)

# ── colours ──────────────────────────────────────────────────────────────
CLR_HNSW      = "#2ecc71"   # green
CLR_BASE_R32  = "#3498db"   # blue
CLR_BASE_R64  = "#9b59b6"   # purple
CLR_OPT1_R32  = "#e67e22"   # orange
CLR_OPT1_R64  = "#e74c3c"   # red

SV = [10, 20, 30, 50, 75, 100, 150, 200, 300, 400]

# ── HNSW M=32 ────────────────────────────────────────────────────────────
HNSW_EF         = [10,    20,    40,    64,    100,   128,   200,   256,   400,   512]
HNSW_QPS        = [1177,  871,   583,   420,   290,   232,   159,   126,   84,    67]
HNSW_RECALL     = [0.8972,0.9437,0.9777,0.9872,0.9923,0.9944,0.9972,0.9980,0.9985,0.9989]
HNSW_P50        = [0.82,  1.13,  1.72,  2.42,  3.49,  4.36,  6.41,  8.04, 12.18, 15.20]
HNSW_P99        = [1.36,  1.72,  2.49,  3.27,  4.74,  5.87,  8.55, 10.85, 16.18, 20.24]

HNSW_C32_QPS    = [12027, 11777, 11098, 9775,  7215,  5813,  4081,  3359,  2264,  1807]
HNSW_C32_RECALL = [0.8974,0.9439,0.9778,0.9873,0.9923,0.9944,0.9972,0.9981,0.9986,0.9991]

# ── DiskANN Baseline R=32 (main, prefetch ON) ────────────────────────────
BASE_R32_QPS    = [826,   658,   555,   422,   325,   264,   185,   144,   93,    67]
BASE_R32_RECALL = [0.8900,0.9274,0.9464,0.9657,0.9772,0.9830,0.9886,0.9916,0.9943,0.9953]
BASE_R32_P50    = [1.17,  1.49,  1.78,  2.37,  3.09,  3.82,  5.44,  7.04, 10.84, 15.03]
BASE_R32_P99    = [1.82,  2.29,  2.57,  3.19,  3.89,  4.79,  6.77,  8.83, 14.30, 20.34]

BASE_R32_C32    = [10295, 10402, 10030, 7966,  6936,  5932,  4611,  3435,  2234,  1551]
BASE_R32_C32_R  = [0.8902,0.9276,0.9466,0.9659,0.9772,0.9830,0.9888,0.9915,0.9943,0.9956]

# ── DiskANN Baseline R=64 (main, prefetch ON) ────────────────────────────
BASE_R64_QPS    = [528,   414,   342,   250,   186,   146,   97,    73,    45,    32]
BASE_R64_RECALL = [0.9477,0.9716,0.9820,0.9895,0.9920,0.9933,0.9964,0.9971,0.9986,0.9988]
BASE_R64_P50    = [1.86,  2.39,  2.90,  3.99,  5.40,  6.84, 10.23, 13.76, 22.17, 31.55]
BASE_R64_P99    = [2.78,  3.43,  4.15,  5.39,  7.37,  9.59, 14.99, 20.45, 34.13, 48.91]

BASE_R64_C32    = [9638,  8114,  7069,  5839,  4566,  3448,  2301,  1601,  977,   662]
BASE_R64_C32_R  = [0.9477,0.9718,0.9821,0.9897,0.9921,0.9934,0.9965,0.9977,0.9986,0.9990]

# ── DiskANN perf_opt_1 R=32 ──────────────────────────────────────────────
OPT1_R32_QPS    = [971,   796,   669,   512,   390,   317,   227,   172,   114,   81]
OPT1_R32_RECALL = [0.8920,0.9310,0.9506,0.9664,0.9760,0.9830,0.9893,0.9914,0.9948,0.9957]
OPT1_R32_P50    = [1.00,  1.24,  1.48,  1.94,  2.58,  3.17,  4.49,  5.88,  8.82, 12.61]
OPT1_R32_P99    = [1.50,  1.84,  2.21,  2.71,  3.30,  3.98,  5.61,  7.66, 12.32, 17.58]

OPT1_R32_C32    = [11160, 10896, 10769, 8588,  7570,  6252,  5032,  3767,  2392,  1652]
OPT1_R32_C32_R  = [0.8921,0.9313,0.9509,0.9666,0.9762,0.9830,0.9894,0.9917,0.9947,0.9959]

# ── DiskANN perf_opt_1 R=64 ──────────────────────────────────────────────
OPT1_R64_QPS    = [646,   506,   414,   304,   224,   177,   117,   86,    52,    36]
OPT1_R64_RECALL = [0.9463,0.9709,0.9821,0.9892,0.9925,0.9935,0.9966,0.9971,0.9985,0.9988]
OPT1_R64_P50    = [1.52,  1.95,  2.40,  3.27,  4.49,  5.63,  8.41, 11.67, 19.18, 27.61]
OPT1_R64_P99    = [2.32,  2.82,  3.36,  4.52,  6.18,  8.13, 13.13, 18.13, 30.73, 45.45]

OPT1_R64_C32    = [10631, 9051,  7902,  6151,  5096,  3887,  2507,  1764,  1022,  704]
OPT1_R64_C32_R  = [0.9467,0.9710,0.9822,0.9893,0.9924,0.9940,0.9969,0.9977,0.9986,0.9988]

# ── Build metrics ────────────────────────────────────────────────────────
BUILD_LABELS = ["HNSW\nM=32", "Base\nR=32", "Base\nR=64", "Opt1\nR=32", "Opt1\nR=64"]
BUILD_TIMES  = [254.9,  292.5,  465.2,  250.3,  389.0]
BUILD_SIZES  = [3.81,   3.98,   4.15,   3.98,   4.15]
BUILD_COLORS = [CLR_HNSW, CLR_BASE_R32, CLR_BASE_R64, CLR_OPT1_R32, CLR_OPT1_R64]


def save(fig, name):
    path = os.path.join(PLOTS_DIR, name)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  {name}")


# ── 1. Build Time + Index Size ──────────────────────────────────────────
def plot_build_metrics():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    ax1.bar(BUILD_LABELS, BUILD_TIMES, color=BUILD_COLORS, edgecolor="white", width=0.6)
    ax1.set_ylabel("Build Time (s)", fontsize=11)
    ax1.set_title("Index Build Time", fontsize=12, fontweight="bold")
    ax1.grid(axis="y", alpha=0.3)
    for i, t in enumerate(BUILD_TIMES):
        ax1.text(i, t + 8, f"{t:.0f}s", ha="center", fontsize=9, fontweight="bold")

    ax2.bar(BUILD_LABELS, BUILD_SIZES, color=BUILD_COLORS, edgecolor="white", width=0.6)
    ax2.set_ylabel("Index Size (GB)", fontsize=11)
    ax2.set_title("Index Size", fontsize=12, fontweight="bold")
    ax2.grid(axis="y", alpha=0.3)
    ax2.set_ylim(0, 5)
    for i, s in enumerate(BUILD_SIZES):
        ax2.text(i, s + 0.06, f"{s:.2f}", ha="center", fontsize=9, fontweight="bold")

    fig.suptitle("Build Metrics: HNSW vs DiskANN (Baseline + Opt1)", fontsize=14, fontweight="bold")
    fig.tight_layout()
    save(fig, "build_metrics.png")


# ── 2. Serial QPS vs Recall — All configs ────────────────────────────────
def plot_qps_vs_recall_serial():
    fig, ax = plt.subplots(figsize=(11, 6.5))
    ax.plot(HNSW_RECALL, HNSW_QPS, "o-", color=CLR_HNSW, lw=2.5, ms=7,
            label="HNSW M=32", zorder=5)
    ax.plot(BASE_R32_RECALL, BASE_R32_QPS, "s-", color=CLR_BASE_R32, lw=2, ms=6,
            label="Baseline R=32")
    ax.plot(BASE_R64_RECALL, BASE_R64_QPS, "^-", color=CLR_BASE_R64, lw=2, ms=6,
            label="Baseline R=64")
    ax.plot(OPT1_R32_RECALL, OPT1_R32_QPS, "s--", color=CLR_OPT1_R32, lw=2, ms=6,
            alpha=0.85, label="Opt1 R=32")
    ax.plot(OPT1_R64_RECALL, OPT1_R64_QPS, "^--", color=CLR_OPT1_R64, lw=2, ms=6,
            alpha=0.85, label="Opt1 R=64")

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("QPS (serial, single client)", fontsize=12)
    ax.set_title("Serial QPS vs Recall: HNSW vs Baseline vs perf_opt_1",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=10, loc="upper right")
    ax.grid(True, alpha=0.3)
    ax.set_xlim(0.88, 1.001)
    ax.set_ylim(0, 1300)
    save(fig, "qps_vs_recall_serial.png")


# ── 3. Serial QPS vs Recall — Concurrent C=32 ───────────────────────────
def plot_qps_vs_recall_concurrent():
    fig, ax = plt.subplots(figsize=(11, 6.5))
    ax.plot(HNSW_C32_RECALL, HNSW_C32_QPS, "o-", color=CLR_HNSW, lw=2.5, ms=7,
            label="HNSW M=32", zorder=5)
    ax.plot(BASE_R32_C32_R, BASE_R32_C32, "s-", color=CLR_BASE_R32, lw=2, ms=6,
            label="Baseline R=32")
    ax.plot(BASE_R64_C32_R, BASE_R64_C32, "^-", color=CLR_BASE_R64, lw=2, ms=6,
            label="Baseline R=64")
    ax.plot(OPT1_R32_C32_R, OPT1_R32_C32, "s--", color=CLR_OPT1_R32, lw=2, ms=6,
            alpha=0.85, label="Opt1 R=32")
    ax.plot(OPT1_R64_C32_R, OPT1_R64_C32, "^--", color=CLR_OPT1_R64, lw=2, ms=6,
            alpha=0.85, label="Opt1 R=64")

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("QPS (C=32)", fontsize=12)
    ax.set_title("Concurrent QPS vs Recall (C=32): HNSW vs Baseline vs perf_opt_1",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=10, loc="upper right")
    ax.grid(True, alpha=0.3)
    ax.set_xlim(0.88, 1.001)
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{x/1000:.0f}K"))
    save(fig, "qps_vs_recall_concurrent.png")


# ── 4. P50 Latency vs Recall ────────────────────────────────────────────
def plot_p50_vs_recall():
    fig, ax = plt.subplots(figsize=(11, 6.5))
    ax.plot(HNSW_RECALL, HNSW_P50, "o-", color=CLR_HNSW, lw=2.5, ms=7,
            label="HNSW M=32", zorder=5)
    ax.plot(BASE_R32_RECALL, BASE_R32_P50, "s-", color=CLR_BASE_R32, lw=2, ms=6,
            label="Baseline R=32")
    ax.plot(BASE_R64_RECALL, BASE_R64_P50, "^-", color=CLR_BASE_R64, lw=2, ms=6,
            label="Baseline R=64")
    ax.plot(OPT1_R32_RECALL, OPT1_R32_P50, "s--", color=CLR_OPT1_R32, lw=2, ms=6,
            alpha=0.85, label="Opt1 R=32")
    ax.plot(OPT1_R64_RECALL, OPT1_R64_P50, "^--", color=CLR_OPT1_R64, lw=2, ms=6,
            alpha=0.85, label="Opt1 R=64")

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("P50 Latency (ms)", fontsize=12)
    ax.set_title("P50 Latency vs Recall (Serial): HNSW vs Baseline vs Opt1",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=10)
    ax.grid(True, alpha=0.3)
    ax.set_xlim(0.88, 1.001)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(ticker.ScalarFormatter())
    ax.yaxis.set_minor_formatter(ticker.NullFormatter())
    save(fig, "p50_vs_recall_serial.png")


# ── 5. P99 Latency vs Recall ────────────────────────────────────────────
def plot_p99_vs_recall():
    fig, ax = plt.subplots(figsize=(11, 6.5))
    ax.plot(HNSW_RECALL, HNSW_P99, "o-", color=CLR_HNSW, lw=2.5, ms=7,
            label="HNSW M=32", zorder=5)
    ax.plot(BASE_R32_RECALL, BASE_R32_P99, "s-", color=CLR_BASE_R32, lw=2, ms=6,
            label="Baseline R=32")
    ax.plot(BASE_R64_RECALL, BASE_R64_P99, "^-", color=CLR_BASE_R64, lw=2, ms=6,
            label="Baseline R=64")
    ax.plot(OPT1_R32_RECALL, OPT1_R32_P99, "s--", color=CLR_OPT1_R32, lw=2, ms=6,
            alpha=0.85, label="Opt1 R=32")
    ax.plot(OPT1_R64_RECALL, OPT1_R64_P99, "^--", color=CLR_OPT1_R64, lw=2, ms=6,
            alpha=0.85, label="Opt1 R=64")

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("P99 Latency (ms)", fontsize=12)
    ax.set_title("P99 Latency vs Recall (Serial): HNSW vs Baseline vs Opt1",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=10)
    ax.grid(True, alpha=0.3)
    ax.set_xlim(0.88, 1.001)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(ticker.ScalarFormatter())
    ax.yaxis.set_minor_formatter(ticker.NullFormatter())
    save(fig, "p99_vs_recall_serial.png")


# ── 6. Opt1 Speedup over Baseline (R=32 serial bar chart) ───────────────
def plot_opt1_speedup_serial():
    speedup_r32 = [(o/b - 1)*100 for o, b in zip(OPT1_R32_QPS, BASE_R32_QPS)]
    speedup_r64 = [(o/b - 1)*100 for o, b in zip(OPT1_R64_QPS, BASE_R64_QPS)]

    fig, ax = plt.subplots(figsize=(12, 5.5))
    x = np.arange(len(SV))
    w = 0.35
    ax.bar(x - w/2, speedup_r32, w, label="R=32 Speedup", color=CLR_OPT1_R32)
    ax.bar(x + w/2, speedup_r64, w, label="R=64 Speedup", color=CLR_OPT1_R64)

    ax.set_xticks(x)
    ax.set_xticklabels([f"sv={sv}" for sv in SV], fontsize=9)
    ax.set_ylabel("Opt1 Speedup over Baseline (%)", fontsize=11)
    ax.set_title("perf_opt_1 Serial QPS Speedup over Baseline (Main Branch)",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=10)
    ax.grid(axis="y", alpha=0.3)
    ax.axhline(0, color="gray", lw=0.8)

    for i in range(len(SV)):
        ax.text(i - w/2, speedup_r32[i] + 0.5, f"{speedup_r32[i]:+.0f}%",
                ha="center", fontsize=7.5, fontweight="bold")
        ax.text(i + w/2, speedup_r64[i] + 0.5, f"{speedup_r64[i]:+.0f}%",
                ha="center", fontsize=7.5, fontweight="bold")

    save(fig, "opt1_speedup_serial.png")


# ── 7. Opt1 Speedup over Baseline (concurrent bar chart) ────────────────
def plot_opt1_speedup_concurrent():
    speedup_r32 = [(o/b - 1)*100 for o, b in zip(OPT1_R32_C32, BASE_R32_C32)]
    speedup_r64 = [(o/b - 1)*100 for o, b in zip(OPT1_R64_C32, BASE_R64_C32)]

    fig, ax = plt.subplots(figsize=(12, 5.5))
    x = np.arange(len(SV))
    w = 0.35
    ax.bar(x - w/2, speedup_r32, w, label="R=32 Speedup", color=CLR_OPT1_R32)
    ax.bar(x + w/2, speedup_r64, w, label="R=64 Speedup", color=CLR_OPT1_R64)

    ax.set_xticks(x)
    ax.set_xticklabels([f"sv={sv}" for sv in SV], fontsize=9)
    ax.set_ylabel("Opt1 Speedup over Baseline (%)", fontsize=11)
    ax.set_title("perf_opt_1 Concurrent (C=32) QPS Speedup over Baseline",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=10)
    ax.grid(axis="y", alpha=0.3)
    ax.axhline(0, color="gray", lw=0.8)

    for i in range(len(SV)):
        ax.text(i - w/2, speedup_r32[i] + 0.3, f"{speedup_r32[i]:+.0f}%",
                ha="center", fontsize=7.5, fontweight="bold")
        ax.text(i + w/2, speedup_r64[i] + 0.3, f"{speedup_r64[i]:+.0f}%",
                ha="center", fontsize=7.5, fontweight="bold")

    save(fig, "opt1_speedup_concurrent.png")


# ── 8. HNSW vs Best DiskANN (serial bar chart) ──────────────────────────
def plot_hnsw_vs_best_diskann():
    # At each recall level, pick the best DiskANN config (highest QPS)
    # Combine all 4 DiskANN configs and find the best at each HNSW recall point
    all_da_recall = (list(zip(BASE_R32_RECALL, BASE_R32_QPS, ["Base R=32"]*10, SV))
                   + list(zip(BASE_R64_RECALL, BASE_R64_QPS, ["Base R=64"]*10, SV))
                   + list(zip(OPT1_R32_RECALL, OPT1_R32_QPS, ["Opt1 R=32"]*10, SV))
                   + list(zip(OPT1_R64_RECALL, OPT1_R64_QPS, ["Opt1 R=64"]*10, SV)))

    # Select comparison points from HNSW
    hnsw_points = [(0.8972, 1177, "ef=10"), (0.9437, 871, "ef=20"),
                   (0.9777, 583, "ef=40"), (0.9872, 420, "ef=64"),
                   (0.9923, 290, "ef=100"), (0.9972, 159, "ef=200"),
                   (0.9985, 84, "ef=400")]

    recall_labels = []
    hnsw_vals = []
    best_da_vals = []
    best_da_labels = []

    for h_recall, h_qps, h_label in hnsw_points:
        # Find closest DA config by recall
        best = None
        for da_r, da_q, da_name, da_sv in all_da_recall:
            if abs(da_r - h_recall) < 0.008:
                if best is None or da_q > best[1]:
                    best = (da_r, da_q, f"{da_name} sv={da_sv}")
        if best:
            recall_labels.append(f"~{h_recall:.3f}")
            hnsw_vals.append(h_qps)
            best_da_vals.append(best[1])
            best_da_labels.append(best[2])

    fig, ax = plt.subplots(figsize=(13, 6))
    x = np.arange(len(recall_labels))
    w = 0.35

    ax.bar(x - w/2, hnsw_vals, w, label="HNSW M=32", color=CLR_HNSW)
    ax.bar(x + w/2, best_da_vals, w, label="Best DiskANN (any config)", color=CLR_OPT1_R32)

    for i in range(len(recall_labels)):
        ratio = hnsw_vals[i] / best_da_vals[i]
        y = max(hnsw_vals[i], best_da_vals[i])
        color = "green" if ratio > 1.0 else "red"
        ax.text(i, y + 20, f"{ratio:.2f}x", ha="center", fontsize=8.5,
                fontweight="bold", color=color)

    ax.set_xticks(x)
    ax.set_xticklabels(recall_labels, fontsize=9)
    ax.set_ylabel("QPS (serial)", fontsize=11)
    ax.set_xlabel("Target Recall", fontsize=11)
    ax.set_title("Serial QPS: HNSW vs Best DiskANN at Comparable Recall",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=10)
    ax.grid(axis="y", alpha=0.3)
    save(fig, "hnsw_vs_best_diskann_serial.png")


# ── 9. Latency comparison (P50 + P99 bar charts at matched recall) ──────
def plot_latency_comparison():
    # Select recall points where we can compare HNSW vs Base R=32 vs Opt1 R=32
    recall_labels = ["~0.89", "~0.93", "~0.95", "~0.977", "~0.983", "~0.989", "~0.992", "~0.995"]

    # HNSW P50/P99 at these recalls
    hnsw_p50 = [0.82, 1.13, 1.13, 1.72, 2.42, 3.49, 3.49, 4.36]
    hnsw_p99 = [1.36, 1.72, 1.72, 2.49, 3.27, 4.74, 4.74, 5.87]

    # Baseline R=32 closest SV
    base_p50 = [1.17, 1.49, 1.78, 2.37, 3.09, 3.82, 5.44, 7.04]
    base_p99 = [1.82, 2.29, 2.57, 3.19, 3.89, 4.79, 6.77, 8.83]

    # Opt1 R=32 closest SV
    opt1_p50 = [1.00, 1.24, 1.48, 1.94, 2.58, 3.17, 4.49, 5.88]
    opt1_p99 = [1.50, 1.84, 2.21, 2.71, 3.30, 3.98, 5.61, 7.66]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 5.5))
    x = np.arange(len(recall_labels))
    w = 0.25

    # P50
    ax1.bar(x - w, hnsw_p50, w, label="HNSW M=32", color=CLR_HNSW)
    ax1.bar(x,     base_p50, w, label="Baseline R=32", color=CLR_BASE_R32)
    ax1.bar(x + w, opt1_p50, w, label="Opt1 R=32", color=CLR_OPT1_R32)
    ax1.set_xticks(x)
    ax1.set_xticklabels(recall_labels, fontsize=8.5)
    ax1.set_ylabel("P50 Latency (ms)", fontsize=11)
    ax1.set_xlabel("Target Recall", fontsize=11)
    ax1.set_title("P50 Latency at Comparable Recall", fontsize=12, fontweight="bold")
    ax1.legend(fontsize=9)
    ax1.grid(axis="y", alpha=0.3)

    # P99
    ax2.bar(x - w, hnsw_p99, w, label="HNSW M=32", color=CLR_HNSW)
    ax2.bar(x,     base_p99, w, label="Baseline R=32", color=CLR_BASE_R32)
    ax2.bar(x + w, opt1_p99, w, label="Opt1 R=32", color=CLR_OPT1_R32)
    ax2.set_xticks(x)
    ax2.set_xticklabels(recall_labels, fontsize=8.5)
    ax2.set_ylabel("P99 Latency (ms)", fontsize=11)
    ax2.set_xlabel("Target Recall", fontsize=11)
    ax2.set_title("P99 Latency at Comparable Recall", fontsize=12, fontweight="bold")
    ax2.legend(fontsize=9)
    ax2.grid(axis="y", alpha=0.3)

    fig.suptitle("Serial Latency: HNSW vs Baseline vs Opt1 (R=32)", fontsize=14, fontweight="bold")
    fig.tight_layout()
    save(fig, "latency_comparison.png")


# ── main ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Generating plots...")
    plot_build_metrics()
    plot_qps_vs_recall_serial()
    plot_qps_vs_recall_concurrent()
    plot_p50_vs_recall()
    plot_p99_vs_recall()
    plot_opt1_speedup_serial()
    plot_opt1_speedup_concurrent()
    plot_hnsw_vs_best_diskann()
    plot_latency_comparison()
    n = 9
    print(f"Done. {n} plots saved to {PLOTS_DIR}/")
