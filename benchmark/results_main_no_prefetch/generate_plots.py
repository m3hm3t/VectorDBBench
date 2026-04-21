#!/usr/bin/env python3
"""Generate plots for the main (prefetch OFF) benchmark report."""

import os
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
PLOTS_DIR = os.path.join(OUT_DIR, "plots")
os.makedirs(PLOTS_DIR, exist_ok=True)

# ── colours ──────────────────────────────────────────────────────────────
CLR_HNSW     = "#2ecc71"
CLR_R32_NOPF = "#3498db"
CLR_R64_NOPF = "#9b59b6"
CLR_R32_PF   = "#7f8c8d"
CLR_OPT4     = "#e74c3c"

# ── data ─────────────────────────────────────────────────────────────────

# DiskANN R=32 prefetch OFF (serial)
R32_NOPF_SV     = [10,    20,    30,    50,    75,    100,   150,   200,   300,   400]
R32_NOPF_QPS    = [1005,  831,   675,   533,   407,   325,   233,   181,   118,   83]
R32_NOPF_RECALL = [0.890, 0.929, 0.950, 0.966, 0.976, 0.983, 0.990, 0.992, 0.995, 0.996]
R32_NOPF_P99    = [1.45,  1.74,  2.17,  2.55,  3.15,  3.94,  5.52,  7.33, 12.02, 17.32]

# DiskANN R=64 prefetch OFF (serial)
R64_NOPF_SV     = [10,    20,    30,    50,    75,    100,   150,   200,   300,   400]
R64_NOPF_QPS    = [650,   525,   431,   319,   237,   186,   124,   90,    55,    38]
R64_NOPF_RECALL = [0.943, 0.970, 0.981, 0.989, 0.992, 0.993, 0.997, 0.997, 0.999, 0.999]
R64_NOPF_P99    = [2.22,  2.73,  3.23,  4.28,  5.79,  7.66, 12.30, 17.23, 29.48, 43.22]

# HNSW M=32 (serial)
HNSW_EF         = [10,    20,    40,    64,    100,   128,   200,   256,   400,   512]
HNSW_QPS        = [1177,  871,   583,   420,   290,   232,   159,   126,   84,    67]
HNSW_RECALL     = [0.897, 0.944, 0.978, 0.987, 0.992, 0.994, 0.997, 0.998, 0.999, 0.999]
HNSW_P99        = [1.36,  1.72,  2.49,  3.27,  4.74,  5.87,  8.55, 10.85, 16.18, 20.24]

# DiskANN R=32 prefetch ON (serial, main baseline)
R32_PF_QPS      = [826,   658,   555,   422,   325,   264,   185,   144,   93,    67]

# opt4 R=32 (serial)
OPT4_QPS        = [959,   767,   660,   500,   383,   312,   221,   170,   112,   80]
OPT4_RECALL     = [0.894, 0.934, 0.954, 0.969, 0.979, 0.983, 0.987, 0.991, 0.995, 0.996]

# Concurrent C=32
R32_NOPF_C32    = [11234, 11069, 10736, 9763,  8641,  6954,  5449,  4107,  2600,  1787]
R64_NOPF_C32    = [None,  11051, None,  None,  None,  None,  None,  None,  None,  None]
# R=64 C=32 full data
R64_C32_SV      = [10,    20,    30,    50,    75,    100,   150,   200,   300,   400]
R64_C32_QPS     = [11051, 10107, 9042,  7024,  5649,  4228,  2764,  1923,  1140,  757]
R64_C32_RECALL  = [0.944, 0.970, 0.981, 0.989, 0.992, 0.993, 0.997, 0.997, 0.999, 0.999]

HNSW_C32_EF     = [10,    20,    40,    64,    100,   128,   200,   256,   400,   512]
HNSW_C32_QPS    = [12027, 11777, 11098, 9775,  7215,  5813,  4081,  3175,  2264,  1808]
HNSW_C32_RECALL = [0.897, 0.944, 0.978, 0.987, 0.992, 0.994, 0.997, 0.998, 0.999, 0.999]

R32_PF_C32      = [10295, 10402, None,  7967,  None,  5932,  None,  3435,  None,  1551]
OPT4_C32        = [11034, 10959, 10689, 9746,  8023,  6895,  5417,  4096,  2626,  1787]


def save(fig, name):
    path = os.path.join(PLOTS_DIR, name)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  {name}")


# ── 1. QPS vs Recall (Serial) — HNSW vs DiskANN ─────────────────────────
def plot_qps_vs_recall_serial():
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(HNSW_RECALL, HNSW_QPS, "o-", color=CLR_HNSW, lw=2.5,
            ms=7, label="HNSW M=32")
    ax.plot(R32_NOPF_RECALL, R32_NOPF_QPS, "s-", color=CLR_R32_NOPF, lw=2.5,
            ms=7, label="DiskANN R=32 (prefetch OFF)")
    ax.plot(R64_NOPF_RECALL, R64_NOPF_QPS, "^-", color=CLR_R64_NOPF, lw=2.5,
            ms=7, label="DiskANN R=64 (prefetch OFF)")

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("QPS (serial)", fontsize=12)
    ax.set_title("Serial QPS vs Recall: HNSW M=32 vs DiskANN (Prefetch OFF)",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=10)
    ax.grid(True, alpha=0.3)
    ax.set_xlim(0.88, 1.001)
    ax.set_ylim(0, 1300)
    save(fig, "qps_vs_recall_serial.png")


# ── 2. QPS vs Recall (Concurrent C=32) — HNSW vs DiskANN ────────────────
def plot_qps_vs_recall_concurrent():
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(HNSW_C32_RECALL, HNSW_C32_QPS, "o-", color=CLR_HNSW, lw=2.5,
            ms=7, label="HNSW M=32 (C=32)")
    ax.plot(R32_NOPF_RECALL, R32_NOPF_C32, "s-", color=CLR_R32_NOPF, lw=2.5,
            ms=7, label="DiskANN R=32 prefetch OFF (C=32)")
    ax.plot(R64_C32_RECALL, R64_C32_QPS, "^-", color=CLR_R64_NOPF, lw=2.5,
            ms=7, label="DiskANN R=64 prefetch OFF (C=32)")

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("QPS (C=32)", fontsize=12)
    ax.set_title("Concurrent QPS vs Recall (C=32): HNSW vs DiskANN (Prefetch OFF)",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=10)
    ax.grid(True, alpha=0.3)
    ax.set_xlim(0.88, 1.001)
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{x/1000:.0f}K"))
    save(fig, "qps_vs_recall_concurrent.png")


# ── 3. Prefetch OFF vs ON vs opt4 (serial bar chart) + HNSW line ─────────
def plot_prefetch_comparison_serial():
    fig, ax = plt.subplots(figsize=(12, 6))
    x = np.arange(len(R32_NOPF_SV))
    w = 0.2
    ax.bar(x - 1.5*w, R32_PF_QPS, w, label="Main (prefetch ON)", color=CLR_R32_PF)
    ax.bar(x - 0.5*w, OPT4_QPS,   w, label="opt4 (prefetch ON + optim.)", color=CLR_OPT4)
    ax.bar(x + 0.5*w, R32_NOPF_QPS, w, label="Main (prefetch OFF)", color=CLR_R32_NOPF)

    # HNSW at comparable recall (interpolated from recall-QPS curve)
    hnsw_at_sv = np.interp(R32_NOPF_RECALL, HNSW_RECALL, HNSW_QPS)
    ax.bar(x + 1.5*w, hnsw_at_sv, w, label="HNSW M=32 (same recall)", color=CLR_HNSW)

    ax.set_xticks(x)
    ax.set_xticklabels([f"sv={sv}\nR={r:.3f}" for sv, r in zip(R32_NOPF_SV, R32_NOPF_RECALL)], fontsize=8)
    ax.set_ylabel("QPS (serial)", fontsize=12)
    ax.set_title("Serial QPS: DiskANN Variants vs HNSW M=32 at Matched Recall",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    save(fig, "prefetch_comparison_serial.png")


# ── 4. Prefetch OFF vs ON vs opt4 (concurrent bar chart) + HNSW ──────────
def plot_prefetch_comparison_concurrent():
    # Use SVs where we have prefetch ON data: 10, 20, 50, 100, 200, 400
    svs_idx  = [0, 1, 3, 5, 7, 9]  # indices into R32_NOPF_SV
    sv_labels = [f"sv={R32_NOPF_SV[i]}\nR={R32_NOPF_RECALL[i]:.3f}" for i in svs_idx]
    pf_on = [R32_PF_C32[i] for i in svs_idx]
    opt4  = [OPT4_C32[i] for i in svs_idx]
    nopf  = [R32_NOPF_C32[i] for i in svs_idx]
    # HNSW at matched recall
    recalls_at = [R32_NOPF_RECALL[i] for i in svs_idx]
    hnsw_at = np.interp(recalls_at, HNSW_C32_RECALL, HNSW_C32_QPS).tolist()

    fig, ax = plt.subplots(figsize=(10, 6))
    x = np.arange(len(svs_idx))
    w = 0.2
    ax.bar(x - 1.5*w, pf_on, w, label="Main (prefetch ON)", color=CLR_R32_PF)
    ax.bar(x - 0.5*w, opt4,  w, label="opt4 (prefetch ON + optim.)", color=CLR_OPT4)
    ax.bar(x + 0.5*w, nopf,  w, label="Main (prefetch OFF)", color=CLR_R32_NOPF)
    ax.bar(x + 1.5*w, hnsw_at, w, label="HNSW M=32 (same recall)", color=CLR_HNSW)

    ax.set_xticks(x)
    ax.set_xticklabels(sv_labels, fontsize=8)
    ax.set_ylabel("QPS (C=32)", fontsize=12)
    ax.set_title("Concurrent QPS (C=32): DiskANN Variants vs HNSW at Matched Recall",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{x/1000:.0f}K"))
    save(fig, "prefetch_comparison_concurrent.png")


# ── 5. HNSW advantage ratio vs recall (serial + concurrent) ─────────────
def plot_hnsw_advantage():
    # At matched recall points from section 2.2
    recall_pts    = [0.89,  0.94,  0.978, 0.987, 0.992, 0.994, 0.997, 0.999]
    r32_vs_hnsw_s = [0.85,  0.95,  0.70,  0.77,  0.80,  0.78,  0.74,  0.99]
    r64_vs_hnsw_s = [None,  0.75,  0.74,  0.76,  0.82,  0.80,  0.57,  0.65]
    # Concurrent from section 4.1
    r32_vs_hnsw_c = [0.93,  0.94,  0.78,  0.71,  0.76,  0.71,  0.64,  0.79]
    r64_vs_hnsw_c = [None,  0.94,  0.82,  0.72,  0.78,  0.73,  0.47,  0.50]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5), sharey=True)

    # Serial
    ax1.plot(recall_pts, r32_vs_hnsw_s, "s-", color=CLR_R32_NOPF, lw=2, ms=7,
             label="R=32 vs HNSW")
    r64_r = [r for r, v in zip(recall_pts, r64_vs_hnsw_s) if v is not None]
    r64_v = [v for v in r64_vs_hnsw_s if v is not None]
    ax1.plot(r64_r, r64_v, "^-", color=CLR_R64_NOPF, lw=2, ms=7,
             label="R=64 vs HNSW")
    ax1.axhline(1.0, color="gray", ls="--", alpha=0.5)
    ax1.set_xlabel("Recall@10", fontsize=11)
    ax1.set_ylabel("DiskANN / HNSW throughput ratio", fontsize=11)
    ax1.set_title("Serial: DiskANN / HNSW ratio", fontsize=12, fontweight="bold")
    ax1.legend(fontsize=9)
    ax1.grid(True, alpha=0.3)
    ax1.set_ylim(0.4, 1.1)
    ax1.set_xlim(0.88, 1.001)

    # Concurrent
    ax2.plot(recall_pts, r32_vs_hnsw_c, "s-", color=CLR_R32_NOPF, lw=2, ms=7,
             label="R=32 vs HNSW")
    r64_rc = [r for r, v in zip(recall_pts, r64_vs_hnsw_c) if v is not None]
    r64_vc = [v for v in r64_vs_hnsw_c if v is not None]
    ax2.plot(r64_rc, r64_vc, "^-", color=CLR_R64_NOPF, lw=2, ms=7,
             label="R=64 vs HNSW")
    ax2.axhline(1.0, color="gray", ls="--", alpha=0.5)
    ax2.set_xlabel("Recall@10", fontsize=11)
    ax2.set_title("Concurrent (C=32): DiskANN / HNSW ratio", fontsize=12,
                  fontweight="bold")
    ax2.legend(fontsize=9)
    ax2.grid(True, alpha=0.3)
    ax2.set_xlim(0.88, 1.001)

    fig.suptitle("DiskANN (Prefetch OFF) vs HNSW M=32 Throughput Ratio",
                 fontsize=14, fontweight="bold", y=1.02)
    fig.tight_layout()
    save(fig, "hnsw_advantage_ratio.png")


# ── 6. P99 latency vs recall (serial) ───────────────────────────────────
def plot_p99_vs_recall():
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(HNSW_RECALL, HNSW_P99, "o-", color=CLR_HNSW, lw=2.5,
            ms=7, label="HNSW M=32")
    ax.plot(R32_NOPF_RECALL, R32_NOPF_P99, "s-", color=CLR_R32_NOPF, lw=2.5,
            ms=7, label="DiskANN R=32 (prefetch OFF)")
    ax.plot(R64_NOPF_RECALL, R64_NOPF_P99, "^-", color=CLR_R64_NOPF, lw=2.5,
            ms=7, label="DiskANN R=64 (prefetch OFF)")

    ax.set_xlabel("Recall@10", fontsize=12)
    ax.set_ylabel("P99 Latency (ms)", fontsize=12)
    ax.set_title("P99 Latency vs Recall: HNSW M=32 vs DiskANN (Prefetch OFF)",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=10)
    ax.grid(True, alpha=0.3)
    ax.set_xlim(0.88, 1.001)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(ticker.ScalarFormatter())
    ax.yaxis.set_minor_formatter(ticker.NullFormatter())
    save(fig, "p99_vs_recall_serial.png")


# ── 7. R=32 vs R=64 at matched recall + HNSW reference ──────────────────
def plot_r32_vs_r64():
    recall_pts = [0.95,  0.97,  0.98,  0.99,  0.993, 0.995, 0.996]
    r64_ratio_s = [0.96,  0.99,  1.33,  1.37,  1.03,  1.05,  0.66]
    r64_ratio_c = [None,  1.04,  1.30,  1.29,  1.03,  1.06,  0.64]

    # HNSW/R=32 ratio at matched recall (serial)
    hnsw_at_recall_s = np.interp(recall_pts, HNSW_RECALL, HNSW_QPS)
    r32_at_recall_s  = np.interp(recall_pts, R32_NOPF_RECALL, R32_NOPF_QPS)
    hnsw_r32_ratio_s = (hnsw_at_recall_s / r32_at_recall_s).tolist()

    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.plot(recall_pts, r64_ratio_s, "s-", color=CLR_R64_NOPF, lw=2.5, ms=8,
            label="Serial: R=64 / R=32")
    r64_rc = [r for r, v in zip(recall_pts, r64_ratio_c) if v is not None]
    r64_vc = [v for v in r64_ratio_c if v is not None]
    ax.plot(r64_rc, r64_vc, "^--", color=CLR_R64_NOPF, lw=2, ms=8, alpha=0.7,
            label="C=32: R=64 / R=32")
    ax.plot(recall_pts, hnsw_r32_ratio_s, "o-", color=CLR_HNSW, lw=2.5, ms=7,
            label="Serial: HNSW / R=32")
    ax.axhline(1.0, color="gray", ls="--", alpha=0.5)
    ax.fill_between([0.975, 0.995], 0.4, 1.7, alpha=0.08, color=CLR_R64_NOPF)
    ax.text(0.985, 1.55, "R=64 sweet spot", ha="center", fontsize=9,
            color=CLR_R64_NOPF, fontstyle="italic")

    ax.set_xlabel("Target Recall@10", fontsize=12)
    ax.set_ylabel("Throughput ratio", fontsize=12)
    ax.set_title("Throughput Ratios at Matched Recall (DiskANN R=64/R=32 and HNSW/R=32)",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=10)
    ax.grid(True, alpha=0.3)
    ax.set_ylim(0.4, 1.7)
    save(fig, "r32_vs_r64_ratio.png")


# ── 8. Build time & index size ───────────────────────────────────────────
def plot_build_metrics():
    labels = ["HNSW\nM=32", "DA R=32\n(pf ON)", "DA R=32\n(pf OFF)", "DA R=64\n(pf OFF)"]
    times  = [254.9, 292.5, 286.4, 443.4]
    sizes  = [3.81,  3.98,  3.98,  4.15]
    colors = [CLR_HNSW, CLR_R32_PF, CLR_R32_NOPF, CLR_R64_NOPF]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4.5))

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

    fig.suptitle("Build Metrics", fontsize=13, fontweight="bold")
    fig.tight_layout()
    save(fig, "build_metrics.png")


# ── main ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Generating plots...")
    plot_qps_vs_recall_serial()
    plot_qps_vs_recall_concurrent()
    plot_prefetch_comparison_serial()
    plot_prefetch_comparison_concurrent()
    plot_hnsw_advantage()
    plot_p99_vs_recall()
    plot_r32_vs_r64()
    plot_build_metrics()
    print(f"Done. {8} plots saved to {PLOTS_DIR}/")
