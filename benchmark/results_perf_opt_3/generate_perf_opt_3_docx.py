#!/usr/bin/env python3
"""Generate perf_opt_3 benchmark report as a Word document with embedded charts."""

import os
import io
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH

# ── colour palette (consistent across reports) ──────────────────────────
CLR_BASELINE = "#7f8c8d"   # grey
CLR_OPT2     = "#3498db"   # blue
CLR_OPT3     = "#e74c3c"   # red
CLR_HNSW     = "#2ecc71"   # green
CLR_DA_R64   = "#9b59b6"   # purple

CHART_W = 6.2  # inches

# ── data ────────────────────────────────────────────────────────────────

SVS = [10, 20, 30, 50, 75, 100, 150, 200, 300, 400]

# Serial QPS
SERIAL_OPT2   = [975.8, 795.5, 672.2, 515.6, 393.2, 317.8, 226.1, 175.0, 114.7, 81.2]
SERIAL_OPT3   = [979.8, 785.2, 672.1, 511.3, 396.7, 318.9, 226.4, 174.6, 113.5, 80.0]
SERIAL_BASE   = [826.3, 658.1, 555.1, 422.3, 325.2, 263.9, 185.3, 143.7,  93.3, 67.2]

SERIAL_DELTA  = [round((o3/o2 - 1)*100, 1) for o2, o3 in zip(SERIAL_OPT2, SERIAL_OPT3)]

# Recall
RECALL_OPT2 = [0.8940, 0.9297, 0.9490, 0.9677, 0.9772, 0.9813, 0.9870, 0.9910, 0.9945, 0.9952]
RECALL_OPT3 = [0.8939, 0.9330, 0.9539, 0.9705, 0.9790, 0.9829, 0.9880, 0.9909, 0.9944, 0.9956]
RECALL_DELTA = [round(o3 - o2, 4) for o2, o3 in zip(RECALL_OPT2, RECALL_OPT3)]

# P99 latency (serial, ms)
P99_OPT2 = [1.45, 1.74, 2.06, 2.54, 3.25, 4.00, 5.68, 7.48, 12.13, 17.54]
P99_OPT3 = [1.45, 1.80, 2.14, 2.62, 3.22, 3.94, 5.65, 7.50, 12.27, 17.86]
P99_DELTA = [round((o3/o2 - 1)*100, 1) for o2, o3 in zip(P99_OPT2, P99_OPT3)]

# Concurrent QPS (C=32)
CONC_OPT2 = [11301, 10979, 10558, 8641, 7177, 6293, 4792, 3772, 2409, 1622]
CONC_OPT3 = [11079, 10781, 10598, 9134, 7517, 6391, 5169, 3872, 2408, 1658]
CONC_BASE = [10295, 10402, 10030, 7967, 6936, 5932, 4611, 3435, 2234, 1551]
CONC_DELTA = [round((o3/o2 - 1)*100, 1) for o2, o3 in zip(CONC_OPT2, CONC_OPT3)]

# Concurrent P99 (C=32, ms)
CONC_P99_OPT2 = [7.83, 7.39, 6.92, 8.07, 9.40, 10.64, 12.77, 15.08, 22.20, 31.22]
CONC_P99_OPT3 = [8.26, 7.77, 7.06, 7.65, 8.96, 10.14, 11.58, 13.85, 21.41, 30.83]
CONC_P99_DELTA = [round((o3/o2 - 1)*100, 1) for o2, o3 in zip(CONC_P99_OPT2, CONC_P99_OPT3)]

# HNSW vs DiskANN opt3 comparison
HNSW_COMP = [
    # (recall_label, hnsw_ef, hnsw_qps, da_sv, da_qps, hnsw_adv_serial, hnsw_c32, da_c32, hnsw_adv_c32)
    ("~0.90", 10, 1177, 10,  980, 1.20, 12027, 11079, 1.09),
    ("~0.95", 20,  871, 30,  672, 1.30, 11777, 10598, 1.11),
    ("~0.98", 40,  583, 75,  397, 1.47, 11098,  7517, 1.48),
    ("~0.987", 64, 420, 100, 319, 1.32,  9775,  6391, 1.53),
    ("~0.992", 100, 290, 200, 175, 1.66, 7215,  3872, 1.86),
    ("~0.994", 128, 232, 300, 114, 2.04, 5813,  2408, 2.41),
    ("~0.997", 200, 159, 400,  80, 1.99, 4081,  1658, 2.46),
]

# Index Build Time & Size
BUILD_TIME = {
    "HNSW M=32":          {"total": 254.9, "breakdown": [("Build", 254.9)],                                              "size_gb": 3.8},
    "DiskANN Baseline":    {"total": 292.5, "breakdown": [("Build", 292.5)],                                              "size_gb": 4.28},
    "DiskANN opt2":        {"total": 529.2, "breakdown": [("Build", 292.5), ("prealloc_neigh", 236.7)],                   "size_gb": 4.28},
    "DiskANN opt3":        {"total": 644.6, "breakdown": [("Build", 292.5), ("prealloc_neigh", 236.7), ("co-locate", 115.4)], "size_gb": 4.10},
}

# DSO breakdown (sv75)
DSO_SV75 = [
    ("pg_diskann.so", 47.78, 48.22),
    ("postgres",      39.73, 38.73),
    ("libc.so.6",     10.86, 11.42),
    ("[unknown]",      1.14,  1.22),
    ("vector.so",      0.23,  0.21),
]

# Function hotspots (sv75)
FUNC_SV75 = [
    ("V4::run_function_with_2",         22.08, 22.71, +0.63),
    ("search_internal",                 10.22, 10.56, +0.34),
    ("NeighborPriorityQueue::insert",    5.29,  5.29,  0.00),
    ("HashMap::insert",                  2.29,  1.99, -0.30),
    ("PgIndexStore::get_neighbors",      1.69,  1.07, -0.62),
    ("RawTable::reserve_rehash",         1.16,  0.96, -0.20),
    ("hash_one",                         1.01,  0.77, -0.24),
    ("small_sort_general (NEW)",         0.00,  0.80, +0.80),
    ("ContainsSimd",                     0.51,  0.60, +0.09),
    ("insertion_sort_shift_left (NEW)",  0.00,  0.27, +0.27),
]

# ── helpers ─────────────────────────────────────────────────────────────

chart_count = 0

def add_chart(doc, fig, width=CHART_W):
    global chart_count
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    doc.add_picture(buf, width=Inches(width))
    last_paragraph = doc.paragraphs[-1]
    last_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    chart_count += 1


def add_heading(doc, text, level=1):
    doc.add_heading(text, level=level)


def add_para(doc, text, bold=False, italic=False, size=10):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(size)
    return p


def make_table(doc, headers, rows, col_widths=None):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    # header
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = h
        for p in cell.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in p.runs:
                run.bold = True
                run.font.size = Pt(8)
    # data
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = table.rows[r_idx + 1].cells[c_idx]
            cell.text = str(val)
            for p in cell.paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in p.runs:
                    run.font.size = Pt(8)
    doc.add_paragraph()  # spacer
    return table


def fmt_pct(v, plus=True):
    s = f"{v:+.1f}%" if plus else f"{v:.1f}%"
    return s


def fmt_int(v):
    return f"{v:,.0f}" if isinstance(v, (int, float)) else str(v)

# ── chart builders ──────────────────────────────────────────────────────

def chart_build_time():
    labels = list(BUILD_TIME.keys())
    totals = [BUILD_TIME[k]["total"] for k in labels]
    sizes  = [BUILD_TIME[k]["size_gb"] for k in labels]
    colors = [CLR_HNSW, CLR_BASELINE, CLR_OPT2, CLR_OPT3]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4))

    # Stacked bar for build time breakdown
    bottoms = [0] * len(labels)
    phase_colors = ["#2c3e50", "#3498db", "#e74c3c"]
    phase_names  = ["Graph build", "prealloc_neigh", "co-locate layout"]
    max_phases = max(len(BUILD_TIME[k]["breakdown"]) for k in labels)
    for phase_idx in range(max_phases):
        vals = []
        for k in labels:
            bd = BUILD_TIME[k]["breakdown"]
            vals.append(bd[phase_idx][1] if phase_idx < len(bd) else 0)
        ax1.bar(labels, vals, bottom=bottoms, color=phase_colors[phase_idx],
                edgecolor="white", label=phase_names[phase_idx])
        bottoms = [b + v for b, v in zip(bottoms, vals)]
    ax1.set_ylabel("Seconds")
    ax1.set_title("Index Build Time")
    ax1.legend(fontsize=7, loc="upper left")
    ax1.grid(axis="y", alpha=0.3)
    for i, t in enumerate(totals):
        ax1.text(i, t + 8, f"{t:.0f}s", ha="center", fontsize=8, fontweight="bold")
    ax1.tick_params(axis="x", labelsize=8)

    # Bar for index size
    ax2.bar(labels, sizes, color=colors, edgecolor="white")
    ax2.set_ylabel("GB")
    ax2.set_title("Index Size")
    ax2.grid(axis="y", alpha=0.3)
    ax2.set_ylim(0, 5.5)
    for i, s in enumerate(sizes):
        ax2.text(i, s + 0.08, f"{s:.2f}", ha="center", fontsize=8, fontweight="bold")
    ax2.tick_params(axis="x", labelsize=8)

    fig.tight_layout()
    return fig


def chart_serial_qps_comparison():
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = range(len(SVS))
    w = 0.28
    ax.bar([i - w for i in x], SERIAL_BASE, w, label="Baseline (main)", color=CLR_BASELINE, edgecolor="white")
    ax.bar(x, SERIAL_OPT2, w, label="perf_opt_2", color=CLR_OPT2, edgecolor="white")
    ax.bar([i + w for i in x], SERIAL_OPT3, w, label="perf_opt_3", color=CLR_OPT3, edgecolor="white")
    ax.set_xlabel("Search Volume (sv)")
    ax.set_ylabel("QPS")
    ax.set_title("Serial QPS: Baseline vs opt2 vs opt3")
    ax.set_xticks(x)
    ax.set_xticklabels(SVS)
    ax.legend(loc="upper right")
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.grid(axis="y", alpha=0.3)
    return fig


def chart_conc_qps_comparison():
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = range(len(SVS))
    w = 0.28
    ax.bar([i - w for i in x], CONC_BASE, w, label="Baseline (main)", color=CLR_BASELINE, edgecolor="white")
    ax.bar(x, CONC_OPT2, w, label="perf_opt_2", color=CLR_OPT2, edgecolor="white")
    ax.bar([i + w for i in x], CONC_OPT3, w, label="perf_opt_3", color=CLR_OPT3, edgecolor="white")
    ax.set_xlabel("Search Volume (sv)")
    ax.set_ylabel("QPS")
    ax.set_title("Concurrent QPS (C=32): Baseline vs opt2 vs opt3")
    ax.set_xticks(x)
    ax.set_xticklabels(SVS)
    ax.legend(loc="upper right")
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.grid(axis="y", alpha=0.3)
    return fig


def chart_opt3_vs_opt2_delta():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4))

    colors_s = [CLR_OPT3 if d >= 0 else CLR_BASELINE for d in SERIAL_DELTA]
    ax1.barh(range(len(SVS)), SERIAL_DELTA, color=colors_s, edgecolor="white")
    ax1.set_yticks(range(len(SVS)))
    ax1.set_yticklabels([f"sv={s}" for s in SVS])
    ax1.set_xlabel("% change vs opt2")
    ax1.set_title("Serial QPS (opt3 vs opt2)")
    ax1.axvline(0, color="black", linewidth=0.5)
    ax1.grid(axis="x", alpha=0.3)
    ax1.invert_yaxis()

    colors_c = [CLR_OPT3 if d >= 0 else CLR_BASELINE for d in CONC_DELTA]
    ax2.barh(range(len(SVS)), CONC_DELTA, color=colors_c, edgecolor="white")
    ax2.set_yticks(range(len(SVS)))
    ax2.set_yticklabels([f"sv={s}" for s in SVS])
    ax2.set_xlabel("% change vs opt2")
    ax2.set_title("Concurrent QPS C=32 (opt3 vs opt2)")
    ax2.axvline(0, color="black", linewidth=0.5)
    ax2.grid(axis="x", alpha=0.3)
    ax2.invert_yaxis()

    fig.tight_layout()
    return fig


def chart_recall_comparison():
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(SVS, RECALL_OPT2, "o-", color=CLR_OPT2, label="perf_opt_2", markersize=5)
    ax.plot(SVS, RECALL_OPT3, "s-", color=CLR_OPT3, label="perf_opt_3", markersize=5)
    ax.set_xlabel("Search Volume (sv)")
    ax.set_ylabel("Recall@10")
    ax.set_title("Recall: opt2 vs opt3")
    ax.legend()
    ax.grid(alpha=0.3)
    ax.set_ylim(0.88, 1.0)
    return fig


def chart_hnsw_vs_da():
    recalls = [r[0] for r in HNSW_COMP]
    hnsw_serial = [r[2] for r in HNSW_COMP]
    da_serial   = [r[4] for r in HNSW_COMP]
    hnsw_conc   = [r[6] for r in HNSW_COMP]
    da_conc     = [r[7] for r in HNSW_COMP]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
    x = range(len(recalls))
    w = 0.35

    ax1.bar([i - w/2 for i in x], hnsw_serial, w, label="HNSW M=32", color=CLR_HNSW, edgecolor="white")
    ax1.bar([i + w/2 for i in x], da_serial, w, label="DiskANN opt3", color=CLR_OPT3, edgecolor="white")
    ax1.set_xticks(x)
    ax1.set_xticklabels(recalls, fontsize=8)
    ax1.set_xlabel("Recall")
    ax1.set_ylabel("QPS")
    ax1.set_title("Serial QPS: HNSW vs DiskANN opt3")
    ax1.legend(fontsize=8)
    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax1.grid(axis="y", alpha=0.3)

    ax2.bar([i - w/2 for i in x], hnsw_conc, w, label="HNSW M=32", color=CLR_HNSW, edgecolor="white")
    ax2.bar([i + w/2 for i in x], da_conc, w, label="DiskANN opt3", color=CLR_OPT3, edgecolor="white")
    ax2.set_xticks(x)
    ax2.set_xticklabels(recalls, fontsize=8)
    ax2.set_xlabel("Recall")
    ax2.set_ylabel("QPS")
    ax2.set_title("Concurrent QPS (C=32): HNSW vs DiskANN opt3")
    ax2.legend(fontsize=8)
    ax2.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax2.grid(axis="y", alpha=0.3)

    fig.tight_layout()
    return fig


def chart_cumulative_gains():
    serial_pct = [round((o3/b - 1)*100, 1) for o3, b in zip(SERIAL_OPT3, SERIAL_BASE)]
    conc_pct   = [round((o3/b - 1)*100, 1) for o3, b in zip(CONC_OPT3, CONC_BASE)]

    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = range(len(SVS))
    w = 0.35
    ax.bar([i - w/2 for i in x], serial_pct, w, label="Serial QPS", color=CLR_OPT2, edgecolor="white")
    ax.bar([i + w/2 for i in x], conc_pct, w, label="Concurrent QPS (C=32)", color=CLR_OPT3, edgecolor="white")
    ax.set_xlabel("Search Volume (sv)")
    ax.set_ylabel("% Improvement vs Baseline")
    ax.set_title("Cumulative Gains: opt3 vs Baseline (main)")
    ax.set_xticks(x)
    ax.set_xticklabels(SVS)
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    return fig


def chart_profile_hotspots():
    funcs = [f[0][:28] for f in FUNC_SV75]  # truncate for display
    opt2_vals = [f[1] for f in FUNC_SV75]
    opt3_vals = [f[2] for f in FUNC_SV75]

    fig, ax = plt.subplots(figsize=(9, 5))
    y = range(len(funcs))
    h = 0.35
    ax.barh([i - h/2 for i in y], opt2_vals, h, label="perf_opt_2", color=CLR_OPT2, edgecolor="white")
    ax.barh([i + h/2 for i in y], opt3_vals, h, label="perf_opt_3", color=CLR_OPT3, edgecolor="white")
    ax.set_yticks(y)
    ax.set_yticklabels(funcs, fontsize=7)
    ax.set_xlabel("Self Time (%)")
    ax.set_title("pg_diskann.so Function Hotspots (sv75)")
    ax.legend(fontsize=8)
    ax.grid(axis="x", alpha=0.3)
    ax.invert_yaxis()
    fig.tight_layout()
    return fig

# ── document assembly ───────────────────────────────────────────────────

def build_doc():
    doc = Document()

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

    # ── Title ───────────────────────────────────────────────────────────
    add_heading(doc, "Benchmark Report: perf_opt_3 (Co-located Page Layout)", level=1)

    meta = [
        ("Date", "2026-04-06"),
        ("Branch", "mehmet/perf_opt_3 (commit f7ffd9f)"),
        ("Parent", "mehmet/perf_opt_2 (commit d35df07)"),
        ("Baseline", "main (commit aa89351)"),
        ("Change", "+832 / -4 lines across 13 files"),
        ("VM", "Azure Standard_D32s_v6 (20.213.73.125, 32 vCPU, 128 GB RAM)"),
    ]
    for k, v in meta:
        p = doc.add_paragraph()
        run_k = p.add_run(f"{k}: ")
        run_k.bold = True
        run_k.font.size = Pt(9)
        run_v = p.add_run(v)
        run_v.font.size = Pt(9)

    # ── Executive Summary ───────────────────────────────────────────────
    add_heading(doc, "Executive Summary", level=2)
    add_para(doc, (
        "perf_opt_3 adds a co-located page layout on top of perf_opt_2 (prealloc_neigh + "
        "batch_loop_prefetch + cache-diskann-index-across-scans). The new layout co-locates "
        "neighbor lists and vectors on the same pages, enabling page-coalesced reads that "
        "reduce the number of buffer fetches during search."
    ))

    make_table(doc, ["Metric", "opt3 vs opt2", "opt3 vs Baseline"], [
        ["Serial QPS",           "-0.3% avg (within noise)",    "+20.7%"],
        ["Concurrent QPS (C=32)", "+2.1% avg (up to +7.9%)",   "+8.7%"],
        ["P99 latency (serial)",  "+1.0% avg (within noise)",  "-17%"],
        ["Recall",                "+0.0014 avg at low-mid SVs", "Slightly improved"],
        ["Index size",            "-4.2% (4.28 -> 4.10 GB)",   "-4.2%"],
    ])

    add_para(doc, (
        "The co-located layout is search-throughput-neutral for serial workloads and provides "
        "a modest but consistent throughput gain (3-8%) under concurrency at mid-to-high search "
        "volumes. The recall improvement at low SVs (sv30-sv50) suggests the co-located layout "
        "changes graph traversal order in a way that marginally improves neighbor discovery."
    ))

    # ── Environment ─────────────────────────────────────────────────────
    add_heading(doc, "Environment", level=2)
    make_table(doc, ["Parameter", "Value"], [
        ["VM",              "Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM, NVMe SSD)"],
        ["PostgreSQL",      "17.7"],
        ["pg_diskann",      "v0.7.1"],
        ["pgvector",        "0.8.1 (AVX-512)"],
        ["Dataset",         "Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)"],
        ["Index",           "DiskANN R=32, l_value_ib=200"],
        ["Shared buffers",  "32 GB"],
        ["Huge pages",      "ON"],
        ["Benchmark",       "5 runs/SV, 1000 warmup + 1000 timed (serial); 30s/level (conc)"],
    ])

    # ── Index Build Time & Size ──────────────────────────────────────
    add_heading(doc, "Index Build Time & Size", level=2)
    make_table(doc, ["Index", "Graph Build", "prealloc_neigh", "co-locate", "Total", "Size (GB)"], [
        ["HNSW M=32",          "254.9s", "-",      "-",      "254.9s", "3.80"],
        ["DiskANN Baseline",   "292.5s", "-",      "-",      "292.5s", "4.28"],
        ["DiskANN opt2",       "292.5s", "236.7s", "-",      "529.2s", "4.28"],
        ["DiskANN opt3",       "292.5s", "236.7s", "115.4s", "644.6s", "4.10"],
    ])
    add_para(doc, (
        "The base DiskANN graph build (292.5s) is only 1.15x HNSW (254.9s). The extra time "
        "comes from opt2's prealloc_neigh pass (+236.7s) and opt3's co-located page layout "
        "reorganization (+115.4s). Total opt3 build is 2.53x HNSW. The co-located layout "
        "produces a 4.2% smaller index (4.10 GB vs 4.28 GB) due to better page packing."
    ))
    add_chart(doc, chart_build_time())

    # ── Serial QPS ──────────────────────────────────────────────────────
    add_heading(doc, "Serial QPS", level=2)

    rows = []
    for i, sv in enumerate(SVS):
        rows.append([
            str(sv),
            f"{RECALL_OPT2[i]:.4f}",
            f"{RECALL_OPT3[i]:.4f}",
            f"{RECALL_DELTA[i]:+.4f}",
            fmt_int(SERIAL_OPT2[i]),
            fmt_int(SERIAL_OPT3[i]),
            fmt_pct(SERIAL_DELTA[i]),
        ])
    make_table(doc, ["SV", "Recall (opt2)", "Recall (opt3)", "Delta Recall",
                      "opt2 QPS", "opt3 QPS", "Delta %"], rows)

    add_para(doc, (
        "Average serial QPS change: -0.3%, within measurement noise. The co-located "
        "layout does not help or hurt single-threaded search throughput."
    ))

    add_chart(doc, chart_serial_qps_comparison())

    # ── opt3 vs opt2 Delta chart ────────────────────────────────────────
    add_heading(doc, "opt3 vs opt2: Per-SV Delta", level=2)
    add_chart(doc, chart_opt3_vs_opt2_delta())
    add_para(doc, (
        "Serial changes are within noise (-1.5% to +0.9%). Concurrent shows meaningful "
        "gains at sv50-sv200 (+2.7% to +7.9%), where page-coalesced reads reduce buffer "
        "manager contention under parallel load."
    ))

    # ── Recall ──────────────────────────────────────────────────────────
    add_heading(doc, "Recall Comparison", level=2)
    add_chart(doc, chart_recall_comparison())
    add_para(doc, (
        "At sv20-sv75, recall improves by 0.0016-0.0049. The co-located layout changes which "
        "neighbors are loaded first, marginally improving early-path neighbor quality. The "
        "effect vanishes at high SVs where the search list is large enough to find all good "
        "neighbors regardless of access order."
    ))

    # ── P99 Latency ─────────────────────────────────────────────────────
    add_heading(doc, "P99 Latency (Serial)", level=2)
    rows = []
    for i, sv in enumerate(SVS):
        rows.append([
            str(sv),
            f"{P99_OPT2[i]:.2f}",
            f"{P99_OPT3[i]:.2f}",
            fmt_pct(P99_DELTA[i]),
        ])
    make_table(doc, ["SV", "opt2 P99 (ms)", "opt3 P99 (ms)", "Delta %"], rows)
    add_para(doc, (
        "Average P99 change: +1.0%, within noise. Slight regression at low SVs (sv20-sv50: "
        "+3-4%), slight improvement at mid SVs (sv75-sv150: -0.5 to -1.5%)."
    ))

    # ── Concurrent QPS ──────────────────────────────────────────────────
    add_heading(doc, "Concurrent QPS (C=32)", level=2)
    rows = []
    for i, sv in enumerate(SVS):
        rows.append([
            str(sv),
            fmt_int(CONC_OPT2[i]),
            fmt_int(CONC_OPT3[i]),
            fmt_pct(CONC_DELTA[i]),
            f"{CONC_P99_OPT2[i]:.2f}",
            f"{CONC_P99_OPT3[i]:.2f}",
            fmt_pct(CONC_P99_DELTA[i]),
        ])
    make_table(doc, ["SV", "opt2 QPS", "opt3 QPS", "QPS Delta %",
                      "opt2 P99", "opt3 P99", "P99 Delta %"], rows)

    add_para(doc, (
        "Average concurrent QPS: +2.1%. The co-located layout shows clear benefit at "
        "sv50-sv200 (+2.7% to +7.9%) with corresponding P99 reductions of 4.7-9.3%. "
        "At sv10-sv20, slight regression (-2.0%), likely noise."
    ))

    add_chart(doc, chart_conc_qps_comparison())

    # ── HNSW Comparison ─────────────────────────────────────────────────
    add_heading(doc, "HNSW M=32 vs DiskANN opt3 Comparison", level=2)
    rows = []
    for r in HNSW_COMP:
        rows.append([
            r[0],
            f"ef={r[1]}",
            fmt_int(r[2]),
            f"sv={r[3]}",
            fmt_int(r[4]),
            f"{r[5]:.2f}x",
            fmt_int(r[6]),
            fmt_int(r[7]),
            f"{r[8]:.2f}x",
        ])
    make_table(doc, ["Recall", "HNSW ef", "HNSW QPS", "DA sv", "DA opt3 QPS",
                      "HNSW Adv (serial)", "HNSW C=32", "DA C=32", "HNSW Adv (C=32)"], rows)

    add_para(doc, (
        "DiskANN opt3 is competitive at low recall (1.09-1.20x gap) but HNSW is "
        "1.7-2.5x faster at recall 0.99+. Build time: HNSW 254.9s vs DiskANN opt3 644.6s."
    ))

    add_chart(doc, chart_hnsw_vs_da())

    # ── Cumulative Gains ────────────────────────────────────────────────
    add_heading(doc, "Cumulative Gains: opt3 vs Baseline", level=2)

    rows = []
    for i, sv in enumerate(SVS):
        s_pct = round((SERIAL_OPT3[i] / SERIAL_BASE[i] - 1) * 100, 1)
        c_pct = round((CONC_OPT3[i] / CONC_BASE[i] - 1) * 100, 1)
        rows.append([
            str(sv),
            fmt_int(SERIAL_BASE[i]),
            fmt_int(SERIAL_OPT3[i]),
            fmt_pct(s_pct),
            fmt_int(CONC_BASE[i]),
            fmt_int(CONC_OPT3[i]),
            fmt_pct(c_pct),
        ])
    make_table(doc, ["SV", "Base Serial", "opt3 Serial", "Delta %",
                      "Base C=32", "opt3 C=32", "Delta %"], rows)

    add_chart(doc, chart_cumulative_gains())

    add_para(doc, (
        "Average cumulative gains: +20.7% serial (same as opt2), +8.7% concurrent "
        "(improvement over opt2's +6.5%), with the additional +2.2 pp from the "
        "co-located layout's buffer contention reduction."
    ))

    # ── Flamegraph Profiling ────────────────────────────────────────────
    add_heading(doc, "Flamegraph Profiling (12 GB shared_buffers)", level=2)

    add_para(doc, "Profiled with perf record -e cpu-clock -g -F 999 for 30s, "
             "index + table prewarmed via pg_prewarm.", italic=True, size=9)

    add_heading(doc, "DSO Breakdown (Self Time, sv75)", level=3)
    rows = []
    for name, o2, o3 in DSO_SV75:
        delta = round(o3 - o2, 2)
        rows.append([name, f"{o2:.2f}%", f"{o3:.2f}%", f"{delta:+.2f} pp"])
    make_table(doc, ["Shared Object", "opt2", "opt3", "Delta"], rows)

    add_heading(doc, "Function Hotspots (pg_diskann.so, sv75)", level=3)
    rows = []
    for name, o2, o3, d in FUNC_SV75:
        rows.append([name, f"{o2:.2f}%", f"{o3:.2f}%", f"{d:+.2f} pp"])
    make_table(doc, ["Function", "opt2", "opt3", "Delta"], rows)

    add_chart(doc, chart_profile_hotspots())

    add_para(doc, (
        "Key profile insight: PgIndexStore::get_neighbors dropped -0.6 pp (fewer buffer "
        "lookups with co-located data). A new small_sort_general call (+0.8 pp) sorts "
        "neighbor IDs by page for batched reads. These costs roughly cancel for serial, "
        "but the reduced buffer pin count pays off under concurrent contention."
    ))

    # ── Conclusion ──────────────────────────────────────────────────────
    add_heading(doc, "Conclusion", level=2)
    make_table(doc, ["Metric", "opt3 vs opt2", "opt3 vs Baseline"], [
        ["Serial QPS",       "Neutral (-0.3%)",       "+20.7%"],
        ["Concurrent (C=32)", "+2.1% (up to +7.9%)",  "+8.7%"],
        ["P99 latency",      "Neutral (+1.0%)",       "-17%"],
        ["Recall",           "Slight improvement",     "Slight improvement"],
        ["Index size",       "-4.2% (4.28 -> 4.10 GB)", "-4.2%"],
    ])

    add_para(doc, (
        "Tradeoff analysis: "
        "Pro: The concurrent QPS improvement (especially +7.9% at sv150) is valuable for "
        "production workloads where multiple clients query simultaneously. The 4% smaller "
        "index size is a minor bonus. "
        "Neutral: Serial QPS, P99 latency, and recall are all within noise. "
        "Con: Build time increases from 292.5s (baseline) to 644.6s (opt3), a 2.2x slowdown. "
        "The opt2 prealloc_neigh pass adds +236.7s and the opt3 co-located page layout "
        "reorganization adds +115.4s. This is a one-time cost that pays back through the "
        "+21% serial QPS and +9% concurrent QPS gains at query time."
    ))

    add_para(doc, (
        "Profile insight: The co-located layout works by reducing PgIndexStore::get_neighbors "
        "overhead (-0.6 pp); when neighbor lists and vectors share a page, fewer buffer pins "
        "are needed. The cost is a new sorting step (small_sort_general, ~1.0 pp) that arranges "
        "neighbor accesses by page order. These costs cancel for serial queries but the reduced "
        "buffer pin count pays off under concurrent contention."
    ))

    add_para(doc, (
        "Recommendation: The co-located page layout is a net positive when concurrent "
        "throughput matters."
    ), bold=True)

    return doc


# ── main ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    doc = build_doc()
    out_dir = os.path.dirname(os.path.abspath(__file__))
    out_path = os.path.join(out_dir, "perf_opt_3_report.docx")
    doc.save(out_path)
    size_kb = os.path.getsize(out_path) / 1024
    print(f"Wrote {out_path}")
    print(f"File size: {size_kb:.0f} KB, charts: {chart_count}")
