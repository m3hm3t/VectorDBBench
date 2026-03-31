#!/usr/bin/env python3
"""Generate optimization_progress_v2.docx with inline charts.

V2 changes from V1:
  - Root Cause #2 rewritten (DiskANNIndex per-scan issue, not upstream alloc)
  - 9 items (merged P1#7 into P0#1, removed P0#5 & P2#11)
  - P0 #1 = Cache DiskANNIndex Across Scans
  - P1 #6 = Replace SipHash in Extension's Prefetch Dedup HashSet
  - P1 expected outcome = +3–5%
  - Projected outcome key-changes updated
"""

import io
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_PATH = os.path.join(SCRIPT_DIR, "optimization_progress_v2.docx")
BASELINE_PLOTS = os.path.join(SCRIPT_DIR, "results_round3_vm3", "plots")
BATCHPF_PLOTS = os.path.join(SCRIPT_DIR, "results_batch_prefetch", "plots")

# Colours
BLUE = "#1B3A5C"
ORANGE = "#E07020"
GREEN = "#27AE60"
GRAY = "#808080"
LIGHT_BLUE = "#4A90D9"
RED = "#C0392B"

# ─── helpers ────────────────────────────────────────────────────────

def narrow_margins(doc):
    for section in doc.sections:
        section.top_margin = Cm(1.5)
        section.bottom_margin = Cm(1.5)
        section.left_margin = Cm(1.8)
        section.right_margin = Cm(1.8)


def h(doc, text, level=1):
    heading = doc.add_heading(text, level=level)
    for r in heading.runs:
        r.font.color.rgb = RGBColor(0x1B, 0x3A, 0x5C)
    return heading


def p(doc, text, bold=False, italic=False, size=10, after=0):
    para = doc.add_paragraph()
    run = para.add_run(text)
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(size)
    if after:
        para.paragraph_format.space_after = Pt(after)
    return para


def p_rich(doc, segments, size=10, after=0):
    """Add paragraph with mixed bold/italic segments.
    segments: list of (text, bold, italic)
    """
    para = doc.add_paragraph()
    for text, bold, italic in segments:
        run = para.add_run(text)
        run.bold = bold
        run.italic = italic
        run.font.size = Pt(size)
    if after:
        para.paragraph_format.space_after = Pt(after)
    return para


def tbl(doc, headers, rows):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, hdr in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = hdr
        for par in cell.paragraphs:
            for run in par.runs:
                run.bold = True
                run.font.size = Pt(8)
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = table.rows[r_idx + 1].cells[c_idx]
            cell.text = val
            for par in cell.paragraphs:
                for run in par.runs:
                    run.font.size = Pt(8)
    return table


def add_fig(doc, fig, width=6.5):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    doc.add_picture(buf, width=Inches(width))
    last = doc.paragraphs[-1]
    last.alignment = WD_ALIGN_PARAGRAPH.CENTER


def add_png(doc, path, width=6.5):
    if not os.path.exists(path):
        p(doc, f"[Missing: {os.path.basename(path)}]", italic=True, size=8)
        return
    doc.add_picture(path, width=Inches(width))
    last = doc.paragraphs[-1]
    last.alignment = WD_ALIGN_PARAGRAPH.CENTER


# ─── chart generators ──────────────────────────────────────────────

def plot_baseline_gap():
    """3-panel bar: QPS serial, P50 latency, concurrent QPS."""
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.8))
    w = 0.35

    # QPS comparison
    ax = axes[0]
    labels = ["~0.99 recall", "~0.997 recall"]
    hnsw = [263, 141]
    da = [193, 98]
    x = np.arange(len(labels))
    ax.bar(x - w/2, hnsw, w, label="HNSW", color=BLUE)
    ax.bar(x + w/2, da, w, label="DiskANN", color=ORANGE)
    ax.set_ylabel("QPS (serial)")
    ax.set_title("Serial QPS", fontsize=10, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8)
    ax.legend(fontsize=8)
    for i, (h_v, d_v) in enumerate(zip(hnsw, da)):
        ax.text(i - w/2, h_v + 3, str(h_v), ha="center", fontsize=7)
        ax.text(i + w/2, d_v + 3, str(d_v), ha="center", fontsize=7)

    # P50 latency
    ax = axes[1]
    labels = ["~0.99 recall"]
    hnsw_l = [3.84]
    da_l = [5.23]
    x = np.arange(len(labels))
    ax.bar(x - w/2, hnsw_l, w, label="HNSW", color=BLUE)
    ax.bar(x + w/2, da_l, w, label="DiskANN", color=ORANGE)
    ax.set_ylabel("P50 Latency (ms)")
    ax.set_title("P50 Latency", fontsize=10, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8)
    ax.legend(fontsize=8)
    for i, (h_v, d_v) in enumerate(zip(hnsw_l, da_l)):
        ax.text(i - w/2, h_v + 0.05, f"{h_v:.2f}", ha="center", fontsize=7)
        ax.text(i + w/2, d_v + 0.05, f"{d_v:.2f}", ha="center", fontsize=7)

    # Concurrent QPS
    ax = axes[2]
    labels = ["C=32"]
    hnsw_c = [6624]
    da_c = [4563]
    x = np.arange(len(labels))
    ax.bar(x - w/2, hnsw_c, w, label="HNSW", color=BLUE)
    ax.bar(x + w/2, da_c, w, label="DiskANN", color=ORANGE)
    ax.set_ylabel("QPS")
    ax.set_title("Concurrent QPS (C=32)", fontsize=10, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8)
    ax.legend(fontsize=8)
    for i, (h_v, d_v) in enumerate(zip(hnsw_c, da_c)):
        ax.text(i - w/2, h_v + 50, f"{h_v:,}", ha="center", fontsize=7)
        ax.text(i + w/2, d_v + 50, f"{d_v:,}", ha="center", fontsize=7)

    fig.suptitle("Baseline: HNSW vs DiskANN", fontsize=12, fontweight="bold", y=1.02)
    fig.tight_layout()
    return fig


def plot_root_causes_pie():
    """Pie chart showing extension CPU breakdown."""
    fig, ax = plt.subplots(figsize=(5.5, 3.8))
    labels = [
        "Prefetch FFI\n(28.9%)",
        "Buffer read\n(12.8%)",
        "Next results\n(17.4%)",
        "Get neighbors\n(7.4%)",
        "Buffer release\n(3.7%)",
        "Other ext\n(4.3%)",
        "CORE (PG)\n(21.1%)",
        "PG + OTHER\n(4.4%)",
    ]
    sizes = [28.9, 12.8, 17.4, 7.4, 3.7, 4.3, 21.1, 4.4]
    colors = ["#E07020", "#F4A460", "#4A90D9", "#87CEEB", "#B0C4DE",
              "#D3D3D3", "#2E8B57", "#90EE90"]
    explode = [0.08, 0.03, 0, 0, 0, 0, 0, 0]
    ax.pie(sizes, labels=labels, colors=colors, explode=explode,
           autopct=lambda pct: f"{pct:.1f}%" if pct > 5 else "",
           startangle=90, textprops={"fontsize": 7})
    ax.set_title("Pre-Optimization CPU Breakdown (DiskANN R32, L=150)",
                 fontsize=10, fontweight="bold")
    return fig


def plot_page_faults():
    """Bar chart: page faults comparison."""
    fig, ax = plt.subplots(figsize=(4.5, 3))
    labels = ["HNSW", "DiskANN"]
    vals = [10, 146000]
    bars = ax.bar(labels, vals, color=[BLUE, ORANGE], width=0.5)
    ax.set_ylabel("Page Faults (30s)")
    ax.set_title("Minor Page Faults — 13,000× Gap", fontsize=10, fontweight="bold")
    ax.set_yscale("log")
    ax.set_ylim(1, 500000)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width()/2, v * 1.3,
                f"{v:,}", ha="center", fontsize=9, fontweight="bold")
    fig.tight_layout()
    return fig


def plot_opt1_qps_before_after():
    """Grouped bar: QPS before/after batch prefetch — DA-R32."""
    fig, ax = plt.subplots(figsize=(7, 3.8))
    lis = [10, 20, 30, 50, 75, 100, 150, 200, 300, 400]
    before = [849, 680, 547, 433, 337, 274, 193, 152, 98, 69]
    after  = [998, 811, 666, 506, 393, 313, 223, 166, 112, 81]
    x = np.arange(len(lis))
    w = 0.35
    ax.bar(x - w/2, before, w, label="Before (baseline)", color=GRAY)
    ax.bar(x + w/2, after, w, label="After (batch prefetch)", color=GREEN)
    for i in range(len(lis)):
        pct = (after[i] - before[i]) / before[i] * 100
        ax.text(i + w/2, after[i] + 8, f"+{pct:.0f}%", ha="center", fontsize=6, color=GREEN)
    ax.set_xlabel("L_is (search list size)")
    ax.set_ylabel("Serial QPS")
    ax.set_title("Opt #1: Serial QPS Before/After — DA-R32", fontsize=10, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(lis, fontsize=8)
    ax.legend(fontsize=8)
    fig.tight_layout()
    return fig


def plot_opt1_cpu_shift():
    """Stacked horizontal bar: CPU profile before vs after."""
    fig, ax = plt.subplots(figsize=(7, 2.8))
    categories = ["Prefetch", "Neighbors", "Next results", "Buffer read",
                  "Buffer release", "Other ext", "CORE", "PG+OTHER"]
    before = [28.9, 7.4, 17.4, 12.8, 3.7, 4.3, 21.1, 4.4]
    after  = [0.0, 19.6, 22.0, 15.1, 4.1, 8.0, 25.8, 5.4]
    colors = ["#E07020", "#87CEEB", "#4A90D9", "#F4A460", "#B0C4DE",
              "#D3D3D3", "#2E8B57", "#90EE90"]

    for label, vals, y_pos in [("Before", before, 1.5), ("After", after, 0.5)]:
        left = 0
        for i, (cat, v) in enumerate(zip(categories, vals)):
            ax.barh(y_pos, v, left=left, height=0.7, color=colors[i],
                    edgecolor="white", linewidth=0.5)
            if v > 3:
                ax.text(left + v/2, y_pos, f"{v:.0f}%", ha="center", va="center",
                        fontsize=6, fontweight="bold")
            left += v

    ax.set_yticks([0.5, 1.5])
    ax.set_yticklabels(["After", "Before"], fontsize=9)
    ax.set_xlabel("CPU %")
    ax.set_title("Opt #1: CPU Profile Shift", fontsize=10, fontweight="bold")
    ax.set_xlim(0, 105)

    from matplotlib.patches import Patch
    handles = [Patch(facecolor=colors[i], label=categories[i]) for i in range(len(categories))]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.15),
              ncol=4, fontsize=7)
    fig.tight_layout()
    return fig


def plot_opt1_gap_narrowing():
    """Gap narrowing chart for Opt #1."""
    fig, ax = plt.subplots(figsize=(5.5, 3.5))
    stages = ["Baseline", "After Opt #1"]
    da_qps = [193, 223]
    hnsw_line = 263

    ax.bar(stages, da_qps, color=[ORANGE, GREEN], width=0.45)
    ax.axhline(y=hnsw_line, color=BLUE, linestyle="--", linewidth=2, label=f"HNSW = {hnsw_line}")

    for i, v in enumerate(da_qps):
        gap = hnsw_line / v
        ax.text(i, v + 4, f"{v} QPS\n({gap:.2f}×)", ha="center", fontsize=8, fontweight="bold")

    ax.set_ylabel("Serial QPS at ~0.99 recall")
    ax.set_title("Opt #1: HNSW Gap Narrowing (DA-R32, L=150)", fontsize=10, fontweight="bold")
    ax.legend(fontsize=9)
    ax.set_ylim(0, 310)
    fig.tight_layout()
    return fig


def plot_opt2_serial_improvement():
    """Grouped bar: prealloc serial QPS improvement."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))

    lis = [10, 20, 30, 50, 75, 100, 150, 200, 300, 400]
    x = np.arange(len(lis))
    w = 0.35

    # R32
    ax = axes[0]
    base_r32 = [942, 760, 613, 476, 373, 298, 213, 166, 108, 78]
    pre_r32  = [973, 784, 649, 496, 379, 307, 212, 163, 110, 79]
    ax.bar(x - w/2, base_r32, w, label="Baseline", color=GRAY, alpha=0.8)
    ax.bar(x + w/2, pre_r32, w, label="Prealloc", color=LIGHT_BLUE)
    for i in range(len(lis)):
        pct = (pre_r32[i] - base_r32[i]) / base_r32[i] * 100
        if pct > 0:
            ax.text(i + w/2, pre_r32[i] + 5, f"+{pct:.1f}%", ha="center", fontsize=5.5,
                    color=LIGHT_BLUE)
    ax.set_xlabel("L_is")
    ax.set_ylabel("Serial QPS")
    ax.set_title("diskann_r32 — Serial QPS", fontsize=10, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(lis, fontsize=7)
    ax.legend(fontsize=7)

    # R64
    ax = axes[1]
    base_r64 = [623, 485, 397, 291, 215, 167, 114, 83, 52, 36]
    pre_r64  = [639, 496, 411, 298, 222, 174, 116, 85, 53, 37]
    ax.bar(x - w/2, base_r64, w, label="Baseline", color=GRAY, alpha=0.8)
    ax.bar(x + w/2, pre_r64, w, label="Prealloc", color=LIGHT_BLUE)
    for i in range(len(lis)):
        pct = (pre_r64[i] - base_r64[i]) / base_r64[i] * 100
        if pct > 0:
            ax.text(i + w/2, pre_r64[i] + 4, f"+{pct:.1f}%", ha="center", fontsize=5.5,
                    color=LIGHT_BLUE)
    ax.set_xlabel("L_is")
    ax.set_ylabel("Serial QPS")
    ax.set_title("diskann_r64 — Serial QPS", fontsize=10, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(lis, fontsize=7)
    ax.legend(fontsize=7)

    fig.suptitle("Opt #2: Pre-allocate Vec — Serial QPS Before/After",
                 fontsize=11, fontweight="bold", y=1.02)
    fig.tight_layout()
    return fig


def plot_opt2_concurrent():
    """Grouped bar: prealloc concurrent QPS."""
    fig, axes = plt.subplots(2, 2, figsize=(10, 7))
    lis = [10, 20, 30, 50, 75, 100, 150, 200, 300, 400]
    x = np.arange(len(lis))
    w = 0.35

    datasets = [
        ("R32 C=16", [12238,10562,8917,6779,5258,4226,3076,2366,1595,1158],
                     [12526,10834,9155,7000,5382,4340,3150,2425,1633,1182], "+2.5%"),
        ("R32 C=32", [12137,12008,11245,8726,7754,6472,5119,3851,2515,1776],
                     [12434,12299,11508,9120,7810,6763,5262,3979,2587,1834], "+2.9%"),
        ("R64 C=16", [8672,6841,5642,4163,3125,2476,1693,1251,786,557],
                     [8951,7054,5787,4255,3170,2516,1725,1269,801,565], "+2.1%"),
        ("R64 C=32", [11296,9448,8008,6501,5218,3984,2664,1902,1167,803],
                     [11580,9432,8229,6767,5389,4079,2734,1957,1190,819], "+2.4%"),
    ]

    for idx, (label, base, pre, avg) in enumerate(datasets):
        ax = axes[idx // 2][idx % 2]
        ax.bar(x - w/2, base, w, label="Baseline", color=GRAY, alpha=0.8)
        ax.bar(x + w/2, pre, w, label="Prealloc", color=LIGHT_BLUE)
        ax.set_xlabel("L_is", fontsize=8)
        ax.set_ylabel("QPS", fontsize=8)
        ax.set_title(f"{label}  (avg {avg})", fontsize=9, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(lis, fontsize=6)
        ax.legend(fontsize=6)
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v/1000:.0f}K"))

    fig.suptitle("Opt #2: Concurrent QPS Before/After",
                 fontsize=11, fontweight="bold", y=1.01)
    fig.tight_layout()
    return fig


def plot_opt2_cpu_target():
    """Bar chart: search_neighbor_list_realloc reduction."""
    fig, ax = plt.subplots(figsize=(6, 3.5))
    configs = ["R32\nSV150", "R32\nSV400", "R64\nSV75", "R64\nSV200"]
    baseline = [0.94, 0.81, 0.53, 0.66]
    prealloc = [0.68, 0.61, 0.48, 0.40]
    x = np.arange(len(configs))
    w = 0.3
    ax.bar(x - w/2, baseline, w, label="Baseline", color=GRAY, alpha=0.8)
    ax.bar(x + w/2, prealloc, w, label="Prealloc", color=LIGHT_BLUE)
    for i in range(len(configs)):
        delta = prealloc[i] - baseline[i]
        ax.text(i + w/2, prealloc[i] + 0.02, f"{delta:.2f}pp", ha="center",
                fontsize=7, color=RED)
    ax.set_ylabel("CPU %")
    ax.set_title("search_neighbor_list_realloc — CPU Reduction",
                 fontsize=10, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(configs, fontsize=8)
    ax.legend(fontsize=8)
    ax.set_ylim(0, 1.2)
    fig.tight_layout()
    return fig


def plot_cumulative_progress():
    """Waterfall bar chart: cumulative optimization progress."""
    fig, ax = plt.subplots(figsize=(8, 4.5))

    stages = [
        "Baseline",
        "Opt #1\n(batch prefetch)",
        "Opt #2\n(prealloc Vec)",
        "All P0\n(projected)",
        "P0+P1\n(projected)",
        "P2 layout\n(projected)",
    ]
    qps = [193, 223, 229, 255, 265, 325]
    colors_bars = [ORANGE, GREEN, LIGHT_BLUE, "#A9CCE3", "#A9CCE3", "#D5F5E3"]
    edge_styles = ["solid", "solid", "solid", "dashed", "dashed", "dashed"]

    bars = ax.bar(range(len(stages)), qps, color=colors_bars, width=0.6,
                  edgecolor=[BLUE if e == "solid" else GRAY for e in edge_styles],
                  linewidth=[1.5 if e == "solid" else 1 for e in edge_styles])
    for bar, es in zip(bars, edge_styles):
        if es == "dashed":
            bar.set_linestyle("--")

    ax.axhline(y=263, color=BLUE, linestyle="--", linewidth=2, label="HNSW = 263 QPS")

    for i, v in enumerate(qps):
        gap = 263 / v if v < 263 else v / 263
        if v < 263:
            label = f"{v}\n({gap:.2f}× behind)"
        elif v == 263:
            label = f"{v}\n(parity)"
        else:
            label = f"{v}\n({gap:.2f}× ahead)"
        ax.text(i, v + 8, label, ha="center", fontsize=7, fontweight="bold")

    ax.set_xticks(range(len(stages)))
    ax.set_xticklabels(stages, fontsize=7.5)
    ax.set_ylabel("DA-R32 QPS (serial, ~0.99 recall)")
    ax.set_title("Cumulative Optimization Progress — DiskANN vs HNSW",
                 fontsize=11, fontweight="bold")
    ax.legend(fontsize=9, loc="upper left")
    ax.set_ylim(0, 400)

    ax.axvspan(-0.5, 2.5, alpha=0.06, color=GREEN, label="_nolegend_")
    ax.text(1.0, 370, "Completed", ha="center", fontsize=8, color=GREEN,
            fontweight="bold", fontstyle="italic")
    ax.text(4.0, 370, "Projected", ha="center", fontsize=8, color=GRAY,
            fontweight="bold", fontstyle="italic")

    fig.tight_layout()
    return fig


def plot_gap_waterfall():
    """Gap multiplier progression."""
    fig, ax = plt.subplots(figsize=(7, 3.5))
    stages = ["Baseline", "Opt #1", "Opt #2", "All P0", "P0+P1", "P2 layout"]
    gaps = [1.36, 1.18, 1.15, 1.03, 0.99, 0.81]

    ax.plot(range(len(stages)), gaps, "o-", color=BLUE, linewidth=2, markersize=8, zorder=3)
    ax.fill_between(range(len(stages)), 1.0, gaps,
                    where=[g > 1.0 for g in gaps], alpha=0.15, color=RED)
    ax.fill_between(range(len(stages)), 1.0, gaps,
                    where=[g <= 1.0 for g in gaps], alpha=0.15, color=GREEN)
    ax.axhline(y=1.0, color="black", linestyle="-", linewidth=1.5)

    for i, g in enumerate(gaps):
        label = f"{g:.2f}×" if g > 1.0 else f"{1/g:.2f}× ahead" if g < 1.0 else "parity"
        ax.text(i, g + 0.03, label, ha="center", fontsize=7.5, fontweight="bold")

    ax.set_xticks(range(len(stages)))
    ax.set_xticklabels(stages, fontsize=8)
    ax.set_ylabel("DiskANN / HNSW QPS ratio\n(< 1.0 = DiskANN faster)")
    ax.set_title("HNSW Gap Progression", fontsize=10, fontweight="bold")
    ax.set_ylim(0.3, 1.6)
    ax.axvspan(-0.5, 2.5, alpha=0.06, color=GREEN)
    fig.tight_layout()
    return fig


def plot_optimization_roadmap():
    """Horizontal bar showing all 9 optimizations (V2)."""
    fig, ax = plt.subplots(figsize=(9, 4.5))

    items = [
        ("P0 #2 — Batch Prefetch + C Shim", "P0", "completed"),
        ("P0 #4 — Pre-allocate Neighbor List Vec", "P0", "completed"),
        ("P0 #1 — Cache DiskANNIndex Across Scans", "P0", "not-started"),
        ("P0 #3 — Batch ReadBuffer + Release", "P0", "not-started"),

        ("P1 #6 — Replace SipHash (Prefetch Dedup)", "P1", "not-started"),
        ("P1 #8 — C Shim Full Buffer Loop", "P1", "partial"),
        ("P1 #9 — Eliminate TOAST Fetch", "P1", "not-started"),

        ("P2 #10 — Page Layout Co-location", "P2", "not-started"),
        ("P2 #12 — Async Telemetry", "P2", "not-started"),
    ]

    colors_map = {"completed": GREEN, "partial": "#F0AD4E", "not-started": "#D3D3D3"}
    prio_colors = {"P0": "#1B3A5C", "P1": "#4A90D9", "P2": "#A9CCE3"}

    y_positions = list(range(len(items) - 1, -1, -1))
    for i, (name, prio, status) in enumerate(items):
        y = y_positions[i]
        ax.barh(y, 1, left=0, height=0.6, color=colors_map[status],
                edgecolor="white", linewidth=1)
        ax.barh(y, 0.08, left=-0.12, height=0.6, color=prio_colors[prio])
        ax.text(0.5, y, name, ha="center", va="center", fontsize=7.5,
                fontweight="bold" if status == "completed" else "normal")

    ax.set_yticks([])
    ax.set_xticks([])
    ax.set_xlim(-0.15, 1.05)

    from matplotlib.patches import Patch
    handles = [
        Patch(facecolor=GREEN, label="Completed"),
        Patch(facecolor="#F0AD4E", label="Partially done"),
        Patch(facecolor="#D3D3D3", label="Not started"),
        Patch(facecolor="#1B3A5C", label="P0 (High)"),
        Patch(facecolor="#4A90D9", label="P1 (Medium)"),
        Patch(facecolor="#A9CCE3", label="P2 (Long-term)"),
    ]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.05),
              ncol=6, fontsize=7)
    ax.set_title("Optimization Roadmap — 9 Items", fontsize=11, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["bottom"].set_visible(False)
    ax.spines["left"].set_visible(False)
    fig.tight_layout()
    return fig


# ─── document builder ──────────────────────────────────────────────

def build():
    doc = Document()
    narrow_margins(doc)
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10)

    # ── TITLE ──
    title = doc.add_heading("pg_diskann Performance — Observations & Optimization Progress", level=0)
    for r in title.runs:
        r.font.color.rgb = RGBColor(0x1B, 0x3A, 0x5C)

    p(doc, "Date: March 30, 2026", bold=True, size=10)
    p(doc, "Dataset: Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)", size=9)
    p(doc, "VM: Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM)", size=9)
    p(doc, "PostgreSQL 17.7 — pgvector 0.8.1 (HNSW), pg_diskann 0.7.0 (DiskANN)", size=9)

    # ────────────────────────────────────────────────────────────────
    # SECTION 1 — Observations Summary
    # ────────────────────────────────────────────────────────────────
    h(doc, "1. Observations Summary")
    p(doc, ("We benchmarked HNSW (pgvector) vs DiskANN (pg_diskann) on the same VM, dataset, "
            "and PostgreSQL configuration, followed by three rounds of Linux perf profiling "
            "(cpu-clock sampling at 999 Hz, page-fault tracing, differential flamegraphs). "
            "All data fits in shared_buffers — queries are served entirely from memory."), size=9)

    h(doc, "Key Metrics", level=2)
    tbl(doc,
        ["Metric", "HNSW (pgvector)", "DiskANN (pg_diskann)", "Gap"],
        [
            ["QPS at ~0.99 recall", "263", "193", "1.36×"],
            ["QPS at ~0.997 recall", "141", "96 (R32) / 101 (R64)", "1.47×"],
            ["P50 latency at ~0.99", "3.84 ms", "5.23 ms", "+1.39 ms"],
            ["Buffer throughput", "984 bufs/ms", "630 bufs/ms", "56% gap"],
            ["Page faults (30s)", "~10", "130K–162K", "13,000×"],
            ["Extension CPU overhead", "0% (compiled into PG)", "65–75%", "—"],
            ["Concurrent QPS (C=32)", "6,624", "4,563", "1.45×"],
        ])
    p(doc, "")

    add_fig(doc, plot_baseline_gap())

    add_png(doc, os.path.join(BASELINE_PLOTS, "01_recall_vs_qps.png"))
    p(doc, "Figure: Recall vs QPS — all indexes (baseline, pre-optimization)", italic=True, size=8)

    h(doc, "Three Profiling-Confirmed Root Causes", level=2)
    p_rich(doc, [
        ("Root Cause #1 — Per-buffer FFI overhead (largest contributor): ", True, False),
        ("Each buffer operation crosses the Rust→C FFI boundary, adding sigsetjmp + "
         "check_active_thread + pgrx wrapper overhead per call. DiskANN processes "
         "630 bufs/ms vs HNSW's 984 bufs/ms — a 56% per-buffer efficiency gap.", False, False),
    ], size=9)

    # V2: Root Cause #2 rewritten
    p_rich(doc, [
        ("Root Cause #2 — Per-scan heap allocation (page faults): ", True, False),
        ("The upstream diskann library already pre-allocates NeighborPriorityQueue and its "
         "visited HashSet with estimated capacity, and pools them via ObjectPool<SearchScratch>. "
         "However, pg_diskann creates a new DiskANNIndex per scan (in DiskANNIndexScan::begin()), "
         "which recreates the object pool each time, negating cross-scan reuse. Each scan's fresh "
         "allocation/deallocation cycle causes 130K–162K minor page faults per 30s. The deallocation "
         "path (cfree → brk → unmap_page_range) unmaps pages that get re-faulted on the next scan. "
         "Additionally, the extension's get_neighbors_internal() allocates a std::collections::HashSet "
         "(with SipHash) per call for prefetch block dedup, adding further allocation churn. HNSW uses "
         "PG palloc (C memory context) — stable allocation, ~10 page faults per 30s.", False, False),
    ], size=9)

    p_rich(doc, [
        ("Root Cause #3 — Extension lifecycle overhead: ", True, False),
        ("Per-scan Tokio async runtime creation/destruction, per-query telemetry, "
         "and unbatched buffer pin/unpin. ~12,000 FFI boundary crossings per query.", False, False),
    ], size=9)

    add_fig(doc, plot_page_faults(), width=4.0)
    add_fig(doc, plot_root_causes_pie(), width=5.0)

    p(doc, "The workload is 100% CPU-bound — zero I/O waits, zero lock waits.", bold=True, size=9)

    doc.add_page_break()

    # ────────────────────────────────────────────────────────────────
    # SECTION 2 — Optimization Plan Overview (V2)
    # ────────────────────────────────────────────────────────────────
    h(doc, "2. Optimization Plan Overview")
    p(doc, ("9 optimizations identified from profiling. After code verification against diskann v0.41, "
            "items originally attributed to the upstream library (#1, #6, #7) were found to already be "
            "implemented upstream — the actual issues are in the pg_diskann extension layer. P1 #7 "
            "(Tokio runtime reuse) was merged into P0 #1 (cache DiskANNIndex) since both are solved "
            "by the same fix. P0 #5 (amcostestimate) and P2 #11 (quantization) were removed as out "
            "of scope."), size=9)

    tbl(doc,
        ["Priority", "Items", "Target CPU / Metric", "Expected Outcome"],
        [
            ["P0 (High)", "#1 (incl. former #7), #2, #3, #4",
             "Page faults + Tokio + 26–29% prefetch + 14–17% buffer ops",
             "+15–20% QPS, eliminate page faults"],
            ["P1 (Medium)", "#6, #8, #9",
             "0.9% prefetch dedup + 56% bufs/ms gap + TOAST",
             "+3–5% additional QPS"],
            ["P2 (Long-term)", "#10, #12",
             "Buffer locality + telemetry",
             "Potential to surpass HNSW"],
        ])
    p(doc, "After all P0+P1: estimated ~260–270 QPS at 0.99 recall, ~1.0× gap (parity with HNSW's 263 QPS).",
      bold=True, size=9)

    add_fig(doc, plot_optimization_roadmap())
    p(doc, "Figure: Optimization roadmap — 2 of 9 items completed", italic=True, size=8)

    doc.add_page_break()

    # ────────────────────────────────────────────────────────────────
    # SECTION 3 — Optimization #1
    # ────────────────────────────────────────────────────────────────
    h(doc, "3. Optimization #1 — Batch Prefetch + C Shim [COMPLETED]")
    p_rich(doc, [
        ("Plan items addressed: ", True, False),
        ("P0 #2 (Reduce PrefetchSharedBuffer calls, 26–29% CPU) + P1 #8 (C shim for hot buffer loop, partial)", False, False),
    ], size=9)

    h(doc, "What Changed", level=2)
    p(doc, ("Before: the DiskANN search loop called PrefetchSharedBuffer individually per neighbor "
            "per hop — one Rust→C FFI call each. This was the #1 CPU hotspot at 28.9%."), size=9)
    p(doc, ("After: a C shim function receives a batch of page IDs in a single FFI call, "
            "prefetches them within C, and deduplicates redundant prefetches inline."), size=9)

    h(doc, "Measured Results", level=2)
    tbl(doc,
        ["Metric", "Before", "After", "Change"],
        [
            ["Serial QPS (mean)", "baseline", "+16.2%", "+16.2%"],
            ["Concurrent QPS (mean)", "baseline", "+9.9%", "+9.9%"],
            ["Build time (R=32)", "291.5s", "255.7s", "-12.3%"],
            ["Build time (R=64)", "450.5s", "393.0s", "-12.8%"],
            ["Recall@10", "baseline", "≤±0.003", "unchanged"],
            ["Index size", "4,080 / 4,254 MB", "identical", "0%"],
        ])
    p(doc, "")

    add_fig(doc, plot_opt1_qps_before_after())
    p(doc, "Figure: Serial QPS before/after batch prefetch — DA-R32", italic=True, size=8)

    for fname, caption in [
        ("01_qps_vs_recall_comparison.png", "QPS vs Recall comparison"),
        ("04_concurrent_scaling.png", "Concurrent QPS scaling"),
    ]:
        fpath = os.path.join(BATCHPF_PLOTS, fname)
        if os.path.exists(fpath):
            add_png(doc, fpath)
            p(doc, f"Figure: {caption}", italic=True, size=8)

    h(doc, "CPU Profile Shift", level=2)
    tbl(doc,
        ["Category", "Before", "After", "Delta"],
        [
            ["EXTENSION", "74.5%", "68.8%", "-5.7pp"],
            ["CORE", "21.1%", "25.8%", "+4.7pp"],
            ["PG", "3.7%", "4.6%", "+0.9pp"],
        ])
    p(doc, "")
    tbl(doc,
        ["Subcategory", "Before", "After", "Change"],
        [
            ["search_buffer_prefetch", "28.9%", "0.0%", "ELIMINATED"],
            ["search_get_neighbors_logic", "7.4%", "19.6%", "+12.2pp (absorbed prefetch)"],
            ["search_next_results", "17.4%", "22.0%", "+4.6pp"],
            ["search_buffer_read_data", "12.8%", "15.1%", "+2.3pp"],
        ])
    p(doc, "Of the 28.9pp eliminated: ~12pp absorbed into neighbor logic, ~5pp into next_results, ~12pp is genuine CPU savings.", size=9)

    add_fig(doc, plot_opt1_cpu_shift())
    p(doc, "Figure: CPU profile shift — stacked breakdown before vs after", italic=True, size=8)

    fpath = os.path.join(BATCHPF_PLOTS, "05_cpu_profile_comparison.png")
    if os.path.exists(fpath):
        add_png(doc, fpath)
        p(doc, "Figure: CPU profile comparison (from batch prefetch analysis)", italic=True, size=8)

    h(doc, "Impact on HNSW Gap", level=2)
    tbl(doc,
        ["Index", "Before", "After", "HNSW", "Gap Before", "Gap After"],
        [
            ["DA-R32 (L=150)", "193 QPS", "223 QPS", "263 QPS", "1.36×", "1.18×"],
            ["DA-R64 (L=75)", "191 QPS", "225 QPS", "263 QPS", "1.38×", "1.17×"],
        ])
    p(doc, "")

    add_fig(doc, plot_opt1_gap_narrowing(), width=5.0)

    doc.add_page_break()

    # ────────────────────────────────────────────────────────────────
    # SECTION 4 — Optimization #2
    # ────────────────────────────────────────────────────────────────
    h(doc, "4. Optimization #2 — Pre-allocate Neighbor List Vec [COMPLETED]")
    p_rich(doc, [
        ("Plan item addressed: ", True, False),
        ("P0 #4 (Pre-allocate Neighbor List Vec, 0.6–0.8% CPU)", False, False),
    ], size=9)
    p(doc, "Branch: mehmet/prealloc_neigh (commit d5e7bd5), pg_diskann 0.7.0", size=9)
    p(doc, "Full report: benchmark/results_prealloc_v3/report_prealloc_v3.md", size=9, after=2)

    h(doc, "What Changed", level=2)
    p(doc, ("Single-line change — pre-allocate the Vec in PgNeighborAccessor::get_neighbors "
            "with max_neighbors capacity to avoid per-call reallocation:"), size=9)
    p(doc, "Before: let mut vec_neighbors = Vec::new();\n"
           "After:  let mut vec_neighbors = Vec::with_capacity(max_neighbors);", size=8, after=6)

    h(doc, "Measured Results", level=2)
    p(doc, "Same-VM A/B comparison on pg-diskann-vm-d32v6-auseast-2 (Australia East).", size=9)
    tbl(doc,
        ["Metric", "Change"],
        [
            ["Serial QPS (avg, both indexes)", "+2.5%"],
            ["Concurrent QPS @ C=16 (avg)", "+2.3%"],
            ["Concurrent QPS @ C=32 (avg)", "+2.7%"],
            ["Build time (avg)", "-2.4%"],
            ["Index size", "No change"],
            ["Recall", "No change (within noise)"],
        ])
    p(doc, "")

    add_fig(doc, plot_opt2_serial_improvement())
    p(doc, "Figure: Serial QPS before/after — R32 and R64", italic=True, size=8)

    add_fig(doc, plot_opt2_concurrent())
    p(doc, "Figure: Concurrent QPS before/after — 4 configurations", italic=True, size=8)

    h(doc, "CPU Profile Shift", level=2)
    p(doc, "Target category search_neighbor_list_realloc:", size=9)
    tbl(doc,
        ["Config", "Baseline", "Prealloc", "Reduction"],
        [
            ["diskann_r32_sv150", "0.94%", "0.68%", "-0.26pp"],
            ["diskann_r32_sv400", "0.81%", "0.61%", "-0.20pp"],
            ["diskann_r64_sv75", "0.53%", "0.48%", "-0.05pp"],
            ["diskann_r64_sv200", "0.66%", "0.40%", "-0.26pp"],
        ])
    p(doc, "Top-level CPU categories unchanged — EXTENSION ~70.8% for R32, ~62–64% for R64. "
           "This is a small targeted improvement.", size=9)

    add_fig(doc, plot_opt2_cpu_target(), width=5.0)
    p(doc, "Figure: search_neighbor_list_realloc CPU reduction by config", italic=True, size=8)

    h(doc, "Cumulative Impact on HNSW Gap", level=2)
    tbl(doc,
        ["Stage", "DA-R32 QPS (L=150)", "vs HNSW 263 QPS"],
        [
            ["Baseline (before all opts)", "193", "1.36×"],
            ["After Opt #1 (batch prefetch)", "223", "1.18×"],
            ["After Opt #2 (prealloc Vec)", "~229", "1.15×"],
        ])

    doc.add_page_break()

    # ────────────────────────────────────────────────────────────────
    # SECTION 5 — Remaining Optimizations (V2)
    # ────────────────────────────────────────────────────────────────
    h(doc, "5. Remaining Optimizations — Detailed")

    # ── P0 #1 (V2: Cache DiskANNIndex — merged with former #7) ──
    h(doc, "P0 #1 — Cache DiskANNIndex Across Scans (SearchScratch Pooling + Tokio Runtime Reuse) [NOT STARTED]", level=2)
    p_rich(doc, [("Target: ", True, False),
                 ("130K–162K page faults per 30s + per-scan Tokio runtime overhead (0.2% CPU)", False, False)], size=9)
    p_rich(doc, [("Where: ", True, False), ("Extension (pg_diskann)  |  ", False, False),
                 ("Effort: ", True, False), ("Medium", False, False)], size=9)
    p_rich(doc, [("(Merged: formerly P0 #1 + P1 #7)", True, True)], size=9)
    p_rich(doc, [
        ("Problem: ", True, False),
        ("pg_diskann creates a new DiskANNIndex per scan in DiskANNIndexScan::begin() → "
         "ANNIndexBuilder::build() → new_with_current_thread_runtime(). This recreates the "
         "ObjectPool each scan, so the pre-allocated SearchScratch memory is freed at scan end "
         "and re-allocated at the next scan start, causing the 130K–162K minor page faults per 30s. "
         "Additionally, each scan creates a new current-thread Tokio runtime via "
         "new_with_current_thread_runtime() in diskann-providers, paying runtime setup/teardown "
         "overhead per scan.", False, False),
    ], size=9)
    p_rich(doc, [
        ("Fix: ", True, False),
        ("Cache the DiskANNIndex (which owns both the ObjectPool<SearchScratch> and the Tokio "
         "runtime) per-connection or per-backend using a thread-local or PG memory context, rather "
         "than recreating it per scan. This single change: (1) enables upstream SearchScratch pooling "
         "to work across scans, eliminating page faults since memory stays mapped; (2) reuses the "
         "Tokio current-thread runtime across scans, eliminating per-scan setup/teardown.", False, False),
    ], size=9)
    p_rich(doc, [
        ("Expected impact: ", True, False),
        ("Eliminate 130K–162K page faults/30s. Estimated +3–5% QPS from reduced kernel overhead "
         "(TLB misses, page table walks) and eliminated Tokio runtime churn.", False, False),
    ], size=9)

    # ── P0 #3 ──
    h(doc, "P0 #3 — Batch ReadBuffer + ReleaseBuffer [NOT STARTED]", level=2)
    p_rich(doc, [("Target: ", True, False),
                 ("15.1% CPU (buffer read) + 4.1% CPU (buffer release) = 19.2% post-prefetch", False, False)], size=9)
    p_rich(doc, [("Where: ", True, False), ("Extension (pg_diskann)  |  ", False, False),
                 ("Effort: ", True, False), ("Medium", False, False)], size=9)
    p_rich(doc, [
        ("Problem: ", True, False),
        ("After the batch prefetch optimization, ReadBuffer and UnlockReleaseBuffer are still called "
         "individually per neighbor via separate Rust→C FFI calls. Each call pays sigsetjmp + "
         "check_active_thread overhead. At ~R neighbors per hop and ~20–40 hops per query, this is "
         "thousands of individual FFI crossings.", False, False),
    ], size=9)
    p_rich(doc, [
        ("Fix: ", True, False),
        ("Extend the C shim to accept a batch of page IDs, perform ReadBuffer for all of them in a "
         "single C loop, and return an array of buffer pointers to Rust. Similarly, accumulate buffers "
         "to release and call a batch release function. This collapses thousands of FFI calls into a "
         "handful per query.", False, False),
    ], size=9)
    p_rich(doc, [
        ("Expected impact: ", True, False),
        ("+8–10% QPS. This is the same pattern that worked for prefetch (+16%), applied to read and release.", False, False),
    ], size=9)

    # ── P1 #6 (V2: Prefetch Dedup HashSet, not upstream FxHash) ──
    h(doc, "P1 #6 — Replace SipHash in Extension's Prefetch Dedup HashSet [NOT STARTED]", level=2)
    p_rich(doc, [("Target: ", True, False),
                 ("3.5–4.5% CPU (before prefetch opt); 0.9% CPU (after, due to relative shift)", False, False)], size=9)
    p_rich(doc, [("Where: ", True, False), ("Extension (pg_diskann)  |  ", False, False),
                 ("Effort: ", True, False), ("Low", False, False)], size=9)
    p_rich(doc, [
        ("Problem: ", True, False),
        ("PgIndexStore::get_neighbors_internal() creates a std::collections::HashSet::new() per call "
         "for prefetch block deduplication. This uses RandomState (SipHash-1-3) and is not pre-sized, "
         "causing per-call allocation and slow hashing across thousands of get_neighbors calls per query.", False, False),
    ], size=9)
    p_rich(doc, [
        ("Fix: ", True, False),
        ("Replace the std::collections::HashSet in get_neighbors_internal() with a pre-sized "
         "hashbrown::HashSet (which uses fast foldhash), or use a small fixed-size array/bitmap for "
         "block dedup since the number of distinct blocks per neighbor list is bounded. Optionally, "
         "cache the dedup set across calls to avoid per-call allocation.", False, False),
    ], size=9)
    p_rich(doc, [
        ("Expected impact: ", True, False),
        ("+1–2% QPS from faster hash operations and eliminated per-call allocation in the hot get_neighbors path.", False, False),
    ], size=9)

    # ── P1 #8 ──
    h(doc, "P1 #8 — C Shim for Full Buffer Loop [PARTIALLY DONE]", level=2)
    p_rich(doc, [("Target: ", True, False),
                 ("Residual 56% bufs/ms gap vs HNSW (partially addressed by Opt #1)", False, False)], size=9)
    p_rich(doc, [("Where: ", True, False), ("Extension (pg_diskann)  |  ", False, False),
                 ("Effort: ", True, False), ("High", False, False)], size=9)
    p_rich(doc, [
        ("Problem: ", True, False),
        ("After the batch prefetch optimization, ReadBuffer (15.1%) and ReleaseBuffer (4.1%) still "
         "cross FFI individually. The per-buffer throughput improved from 630 bufs/ms but has not yet "
         "matched HNSW's 984 bufs/ms.", False, False),
    ], size=9)
    p_rich(doc, [
        ("Fix: ", True, False),
        ("Extend the C shim to cover the complete buffer lifecycle: prefetch → read → data access → "
         "release, all within a single C function call per batch of neighbors. This minimizes FFI "
         "crossings to ~1 per hop instead of ~R per hop.", False, False),
    ], size=9)
    p_rich(doc, [
        ("Expected impact: ", True, False),
        ("+1–2% additional QPS beyond Opt #1 (most of the shim benefit was captured by prefetch "
         "batching). The full shim would bring per-buffer throughput closer to 900+ bufs/ms.", False, False),
    ], size=9)

    # ── P1 #9 ──
    h(doc, "P1 #9 — Eliminate Redundant TOAST Fetch [NOT STARTED]", level=2)
    p_rich(doc, [("Target: ", True, False),
                 ("0.4–1.0% CPU (reorder_toast_fetch in PG category)", False, False)], size=9)
    p_rich(doc, [("Where: ", True, False), ("Extension (pg_diskann)  |  ", False, False),
                 ("Effort: ", True, False), ("Medium-High", False, False)], size=9)
    p_rich(doc, [
        ("Problem: ", True, False),
        ("When the NoQuantizer path is used (no quantization), pg_diskann still fetches the full "
         "vector from the heap for reordering, even though the exact vector was already read from "
         "the index during search. This triggers a TOAST decompression path.", False, False),
    ], size=9)
    p_rich(doc, [
        ("Fix: ", True, False),
        ("Cache the vector data from the index read and skip the heap fetch when NoQuantizer is active.", False, False),
    ], size=9)
    p_rich(doc, [
        ("Expected impact: ", True, False),
        ("+0.5–1% QPS.", False, False),
    ], size=9)

    # ── P2 #10 ──
    h(doc, "P2 #10 — Page Layout Co-location [NOT STARTED]", level=2)
    p_rich(doc, [("Target: ", True, False), ("Buffer count per query", False, False)], size=9)
    p_rich(doc, [("Where: ", True, False), ("Extension (pg_diskann)  |  ", False, False),
                 ("Effort: ", True, False), ("High", False, False)], size=9)
    p_rich(doc, [
        ("Problem: ", True, False),
        ("HNSW stores vectors and neighbor lists on the same page — 1 buffer read gives both the "
         "vector data and the neighbor pointers for a given node. DiskANN stores them on separate "
         "pages — 2 buffer reads per hop (one for neighbors, one for vector data). This contributes "
         "to the 1.0–1.4× buffer count ratio.", False, False),
    ], size=9)
    p_rich(doc, [
        ("Fix: ", True, False),
        ("Redesign the page layout to co-locate neighbor lists with their corresponding vectors, "
         "similar to HNSW's approach.", False, False),
    ], size=9)
    p_rich(doc, [
        ("Expected impact: ", True, False),
        ("+15–25% QPS (reduces buffer reads per hop from 2 to 1, cutting buffer manager CPU by ~30%).", False, False),
    ], size=9)

    # ── P2 #12 ──
    h(doc, "P2 #12 — Async/Deferred Telemetry [NOT STARTED]", level=2)
    p_rich(doc, [("Target: ", True, False),
                 ("Tail latency (teardown_telemetry, 0.2%)", False, False)], size=9)
    p_rich(doc, [("Where: ", True, False), ("Extension (pg_diskann)  |  ", False, False),
                 ("Effort: ", True, False), ("Low", False, False)], size=9)
    p_rich(doc, [
        ("Problem: ", True, False),
        ("Per-query telemetry is emitted synchronously via ereport in the query hot path.", False, False),
    ], size=9)
    p_rich(doc, [
        ("Fix: ", True, False),
        ("Buffer telemetry events and flush asynchronously (e.g., on a background timer or at scan end).", False, False),
    ], size=9)
    p_rich(doc, [
        ("Expected impact: ", True, False),
        ("Minimal CPU (0.2%), but may improve P99 tail latency.", False, False),
    ], size=9)

    doc.add_page_break()

    # ────────────────────────────────────────────────────────────────
    # SECTION 6 — Projected Outcome (V2)
    # ────────────────────────────────────────────────────────────────
    h(doc, "6. Projected Outcome")

    tbl(doc,
        ["Stage", "DA-R32 QPS (est.)", "vs HNSW 263 QPS", "Key Changes"],
        [
            ["Baseline (before)", "193", "1.36× slower", "—"],
            ["After Opt #1 (batch prefetch)", "223", "1.18× slower", "Prefetch eliminated"],
            ["After Opt #2 (prealloc Vec)", "~229", "1.15× slower", "Neighbor list realloc reduced"],
            ["After all P0", "~255", "~1.03×", "+Cache DiskANNIndex, +buffer batch"],
            ["After P0+P1", "~260–270", "~1.0× (parity)", "+Prefetch dedup hash, +C shim full, +TOAST skip"],
            ["After P2 (page layout)", "~310–340", "1.2–1.3× faster", "Co-located pages"],
        ])
    p(doc, "")

    add_fig(doc, plot_cumulative_progress())
    p(doc, "Figure: Cumulative QPS progression — completed vs projected", italic=True, size=8)

    add_fig(doc, plot_gap_waterfall())
    p(doc, "Figure: HNSW gap multiplier progression", italic=True, size=8)

    p(doc, ("DiskANN has two inherent advantages currently masked by integration overhead: "
            "AVX-512 distance computation (18.6% CPU vs pgvector's 24%) and zero TOAST "
            "decompression (0% vs pgvector's 11.1%). Once the buffer access overhead is "
            "resolved via P0+P1, these advantages surface. P2 page layout optimization would allow "
            "DiskANN to surpass HNSW."), size=9)

    doc.save(OUT_PATH)
    print(f"Generated: {OUT_PATH}")
    print(f"Size: {os.path.getsize(OUT_PATH):,} bytes")


if __name__ == "__main__":
    build()
