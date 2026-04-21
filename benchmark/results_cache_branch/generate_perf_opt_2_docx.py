#!/usr/bin/env python3
"""Generate perf_opt_2_combined.docx — Combined Results section from cache_branch_report."""

import os, io
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

# ── colour palette ──────────────────────────────────────────────────
C_BASELINE = "#5B9BD5"
C_OPT2     = "#70AD47"
C_POS      = "#70AD47"
C_NEG      = "#C0504D"
C_PREFETCH = "#5B9BD5"
C_PREALLOC = "#ED7D31"
C_CACHE    = "#70AD47"
C_FAULTS_BASE = "#C0504D"
C_FAULTS_OPT2 = "#70AD47"

# ── data ────────────────────────────────────────────────────────────
SV = [10, 20, 30, 50, 75, 100, 150, 200, 300, 400]
RECALL = [0.894, 0.930, 0.949, 0.968, 0.977, 0.981, 0.987, 0.991, 0.995, 0.995]

SERIAL_BASE = [826.3, 658.1, 555.1, 422.3, 325.2, 263.9, 185.3, 143.7, 93.3, 67.2]
SERIAL_OPT2 = [975.8, 795.5, 672.2, 515.6, 393.2, 317.8, 226.1, 175.0, 114.7, 81.2]
SERIAL_DELTA = [18.1, 20.9, 21.1, 22.1, 20.9, 20.4, 22.0, 21.8, 22.9, 20.8]

CONC_BASE = [10294.6, 10401.7, 10029.7, 7966.5, 6936.2, 5931.8, 4611.4, 3435.4, 2234.0, 1551.4]
CONC_OPT2 = [11301.1, 10979.0, 10558.4, 8640.7, 7176.7, 6292.9, 4792.2, 3772.3, 2408.5, 1622.2]
CONC_DELTA = [9.8, 5.6, 5.3, 8.5, 3.5, 6.1, 3.9, 9.8, 7.8, 4.6]

P99_BASE = [1.820, 2.290, 2.573, 3.189, 3.886, 4.787, 6.768, 8.832, 14.296, 20.345]
P99_OPT2 = [1.454, 1.736, 2.059, 2.540, 3.251, 3.995, 5.678, 7.481, 12.133, 17.535]
P99_DELTA = [-20.1, -24.2, -20.0, -20.4, -16.3, -16.5, -16.1, -15.3, -15.1, -13.8]

FAULTS_BASE = 106_827_555
FAULTS_OPT2 = 23_601_722

# ── helpers ─────────────────────────────────────────────────────────
def _fig_to_stream(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf

def add_heading(doc, text, level=1):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)
    return h

def add_para(doc, text, bold=False, italic=False, size=10):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(size)
    return p

def add_table(doc, headers, rows):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = h
        for p in cell.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in p.runs:
                run.bold = True
                run.font.size = Pt(9)
    for r_idx, row_data in enumerate(rows):
        for c_idx, val in enumerate(row_data):
            cell = table.rows[r_idx + 1].cells[c_idx]
            cell.text = str(val)
            for p in cell.paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in p.runs:
                    run.font.size = Pt(9)
    return table

def add_chart(doc, fig, width=6.2):
    buf = _fig_to_stream(fig)
    doc.add_picture(buf, width=Inches(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER

# ── chart functions ─────────────────────────────────────────────────

def chart_serial_qps():
    fig, ax = plt.subplots(figsize=(9, 4.5))
    x = np.arange(len(SV))
    w = 0.35
    ax.bar(x - w/2, SERIAL_BASE, w, label="Baseline (main)", color=C_BASELINE)
    ax.bar(x + w/2, SERIAL_OPT2, w, label="perf_opt_2", color=C_OPT2)
    ax.set_xlabel("Search Volume (L)", fontsize=11)
    ax.set_ylabel("QPS", fontsize=11)
    ax.set_title("Serial QPS — Baseline vs perf_opt_2", fontsize=13, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(SV)
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    for i in range(len(SV)):
        ax.annotate(f"+{SERIAL_DELTA[i]:.1f}%", (x[i] + w/2, SERIAL_OPT2[i]),
                     ha="center", va="bottom", fontsize=7, fontweight="bold", color="#2E7D32")
    fig.tight_layout()
    return fig

def chart_serial_delta():
    fig, ax = plt.subplots(figsize=(9, 4))
    colors = [C_POS if d > 0 else C_NEG for d in SERIAL_DELTA]
    bars = ax.bar(range(len(SV)), SERIAL_DELTA, color=colors)
    ax.set_xlabel("Search Volume (L)", fontsize=11)
    ax.set_ylabel("QPS Improvement (%)", fontsize=11)
    ax.set_title("Serial QPS Improvement — perf_opt_2 vs Baseline", fontsize=13, fontweight="bold")
    ax.set_xticks(range(len(SV)))
    ax.set_xticklabels(SV)
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_ylim(0, 28)
    ax.grid(axis="y", alpha=0.3)
    avg = sum(SERIAL_DELTA) / len(SERIAL_DELTA)
    ax.axhline(avg, color="#FF6F00", linewidth=1.5, linestyle="--", label=f"Avg: +{avg:.1f}%")
    ax.legend()
    for bar, val in zip(bars, SERIAL_DELTA):
        y = bar.get_height()
        ax.annotate(f"+{val:.1f}%", (bar.get_x() + bar.get_width()/2, y),
                     ha="center", va="bottom", fontsize=8, fontweight="bold")
    fig.tight_layout()
    return fig

def chart_conc_qps():
    fig, ax = plt.subplots(figsize=(9, 4.5))
    x = np.arange(len(SV))
    w = 0.35
    ax.bar(x - w/2, CONC_BASE, w, label="Baseline (main)", color=C_BASELINE)
    ax.bar(x + w/2, CONC_OPT2, w, label="perf_opt_2", color=C_OPT2)
    ax.set_xlabel("Search Volume (L)", fontsize=11)
    ax.set_ylabel("QPS", fontsize=11)
    ax.set_title("Concurrent QPS (C=32) — Baseline vs perf_opt_2", fontsize=13, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(SV)
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    for i in range(len(SV)):
        ax.annotate(f"+{CONC_DELTA[i]:.1f}%", (x[i] + w/2, CONC_OPT2[i]),
                     ha="center", va="bottom", fontsize=7, fontweight="bold", color="#2E7D32")
    fig.tight_layout()
    return fig

def chart_conc_delta():
    fig, ax = plt.subplots(figsize=(9, 4))
    colors = [C_POS for _ in CONC_DELTA]
    bars = ax.bar(range(len(SV)), CONC_DELTA, color=colors)
    ax.set_xlabel("Search Volume (L)", fontsize=11)
    ax.set_ylabel("QPS Improvement (%)", fontsize=11)
    ax.set_title("Concurrent QPS Improvement (C=32) — perf_opt_2 vs Baseline", fontsize=13, fontweight="bold")
    ax.set_xticks(range(len(SV)))
    ax.set_xticklabels(SV)
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_ylim(0, 14)
    ax.grid(axis="y", alpha=0.3)
    avg = sum(CONC_DELTA) / len(CONC_DELTA)
    ax.axhline(avg, color="#FF6F00", linewidth=1.5, linestyle="--", label=f"Avg: +{avg:.1f}%")
    ax.legend()
    for bar, val in zip(bars, CONC_DELTA):
        y = bar.get_height()
        ax.annotate(f"+{val:.1f}%", (bar.get_x() + bar.get_width()/2, y),
                     ha="center", va="bottom", fontsize=8, fontweight="bold")
    fig.tight_layout()
    return fig

def chart_p99_improvement():
    fig, ax = plt.subplots(figsize=(9, 4))
    # P99_DELTA is negative (lower = better), show as positive reduction
    improvement = [-d for d in P99_DELTA]
    bars = ax.bar(range(len(SV)), improvement, color="#E65100")
    ax.set_xlabel("Search Volume (L)", fontsize=11)
    ax.set_ylabel("P99 Latency Reduction (%)", fontsize=11)
    ax.set_title("Serial P99 Latency Reduction — perf_opt_2 vs Baseline", fontsize=13, fontweight="bold")
    ax.set_xticks(range(len(SV)))
    ax.set_xticklabels(SV)
    ax.set_ylim(0, 30)
    ax.grid(axis="y", alpha=0.3)
    avg = sum(improvement) / len(improvement)
    ax.axhline(avg, color="#1565C0", linewidth=1.5, linestyle="--", label=f"Avg: −{avg:.1f}%")
    ax.legend()
    for bar, val in zip(bars, improvement):
        y = bar.get_height()
        ax.annotate(f"−{val:.1f}%", (bar.get_x() + bar.get_width()/2, y),
                     ha="center", va="bottom", fontsize=8, fontweight="bold")
    fig.tight_layout()
    return fig

def chart_p99_vs_recall():
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(RECALL, P99_BASE, "o-", color=C_BASELINE, linewidth=2, markersize=6, label="Baseline (main)")
    ax.plot(RECALL, P99_OPT2, "s-", color=C_OPT2, linewidth=2, markersize=6, label="perf_opt_2")
    ax.set_xlabel("Recall@10", fontsize=11)
    ax.set_ylabel("P99 Latency (ms)", fontsize=11)
    ax.set_title("P99 Latency vs Recall — Serial", fontsize=13, fontweight="bold")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    return fig

def chart_page_faults():
    fig, ax = plt.subplots(figsize=(6, 4))
    labels = ["Baseline\n(main)", "perf_opt_2"]
    vals = [FAULTS_BASE / 1e6, FAULTS_OPT2 / 1e6]
    bars = ax.bar(labels, vals, color=[C_FAULTS_BASE, C_FAULTS_OPT2], width=0.5)
    ax.set_ylabel("Minor Page Faults (millions)", fontsize=11)
    ax.set_title("Total Minor Page Faults", fontsize=13, fontweight="bold")
    ax.grid(axis="y", alpha=0.3)
    for bar, v in zip(bars, vals):
        ax.annotate(f"{v:.1f}M", (bar.get_x() + bar.get_width()/2, bar.get_height()),
                     ha="center", va="bottom", fontsize=11, fontweight="bold")
    ax.annotate("−77.9%", xy=(1, vals[1]), xytext=(0.5, (vals[0]+vals[1])/2),
                fontsize=14, fontweight="bold", color=C_FAULTS_OPT2,
                arrowprops=dict(arrowstyle="->", color=C_FAULTS_OPT2, lw=2),
                ha="center")
    fig.tight_layout()
    return fig

def chart_component_contribution():
    """Horizontal bar chart showing component contribution to serial QPS."""
    fig, ax = plt.subplots(figsize=(8, 3.5))
    components = ["batch_loop_prefetch", "prealloc_neigh", "cache-index-across-scans"]
    gains = [20, 2.5, 0]  # serial QPS contribution
    concurrent_gains = [0, 0, 4.5]  # concurrent-only benefit
    colors = [C_PREFETCH, C_PREALLOC, C_CACHE]
    y_pos = np.arange(len(components))
    bars = ax.barh(y_pos, gains, 0.5, label="Serial QPS Gain (%)", color=colors)
    ax.barh(y_pos, concurrent_gains, 0.5, left=gains, label="Concurrent-only Gain (%)",
            color=colors, alpha=0.4, hatch="//")
    ax.set_xlabel("QPS Improvement (%)", fontsize=11)
    ax.set_title("Component Contribution to perf_opt_2", fontsize=13, fontweight="bold")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(components, fontsize=10)
    ax.legend(loc="lower right")
    ax.grid(axis="x", alpha=0.3)
    # Labels
    ax.annotate("+18–22%", (20, 0), ha="left", va="center", fontsize=9, fontweight="bold",
                xytext=(21, 0))
    ax.annotate("+2–3%", (2.5, 1), ha="left", va="center", fontsize=9, fontweight="bold",
                xytext=(3.5, 1))
    ax.annotate("+4–5% conc", (4.5, 2), ha="left", va="center", fontsize=9, fontweight="bold",
                xytext=(5.5, 2))
    fig.tight_layout()
    return fig

def chart_qps_vs_recall():
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(RECALL, SERIAL_BASE, "o-", color=C_BASELINE, linewidth=2, markersize=6, label="Baseline (main)")
    ax.plot(RECALL, SERIAL_OPT2, "s-", color=C_OPT2, linewidth=2, markersize=6, label="perf_opt_2")
    ax.set_xlabel("Recall@10", fontsize=11)
    ax.set_ylabel("QPS (Serial)", fontsize=11)
    ax.set_title("QPS vs Recall — Serial", fontsize=13, fontweight="bold")
    ax.legend()
    ax.grid(alpha=0.3)
    # shade the improvement area
    ax.fill_between(RECALL, SERIAL_BASE, SERIAL_OPT2, alpha=0.15, color=C_OPT2)
    fig.tight_layout()
    return fig

# ── document assembly ───────────────────────────────────────────────
def build_doc():
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)
    style.paragraph_format.space_after = Pt(4)

    # ── Title ──
    title = doc.add_heading("Combined Results: perf_opt_2 Branch", level=0)
    for run in title.runs:
        run.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)

    meta = doc.add_paragraph()
    for label, value in [
        ("Branch: ", "mehmet/perf_opt_2 (commit d35df07)"),
        ("Baseline: ", "main (commit aa89351)"),
        ("Change: ", "+552 / −25 lines across 15 files"),
        ("VM: ", "Azure Standard_D32s_v6 (32 vCPU, 128 GB)"),
        ("Dataset: ", "Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)"),
    ]:
        run = meta.add_run(label)
        run.bold = True
        run.font.size = Pt(10)
        run = meta.add_run(value + "\n")
        run.font.size = Pt(10)

    # ── Introduction ──
    add_para(doc,
        "The index caching optimization was integrated into the perf_opt_2 branch alongside two "
        "other search-path optimizations. This document presents the combined benchmark results.")

    add_heading(doc, "Components", level=2)
    add_table(doc,
        ["Component", "Description"],
        [
            ["batch_loop_prefetch", "Batch buffer prefetch calls via C shim to reduce per-call overhead"],
            ["prealloc_neigh", "Pre-allocate neighbor vectors to avoid per-query heap allocation"],
            ["cache-index-across-scans", "Persist DiskANNIndex across scans to eliminate per-scan setup"],
        ])

    # ── Serial QPS ──
    add_heading(doc, "Serial QPS (perf_opt_2 vs Baseline)", level=1)
    serial_rows = []
    for i in range(len(SV)):
        serial_rows.append([
            str(SV[i]), f"{RECALL[i]:.3f}",
            f"{SERIAL_BASE[i]:.1f}", f"{SERIAL_OPT2[i]:.1f}", f"+{SERIAL_DELTA[i]:.1f}%",
        ])
    add_table(doc, ["SV", "Recall", "Baseline QPS", "perf_opt_2 QPS", "Δ%"], serial_rows)
    doc.add_paragraph()
    add_chart(doc, chart_serial_qps())
    add_chart(doc, chart_serial_delta())

    avg_serial = sum(SERIAL_DELTA) / len(SERIAL_DELTA)
    add_para(doc,
        f"perf_opt_2 delivers a consistent +{avg_serial:.1f}% serial QPS improvement across all "
        f"search volumes, ranging from +{min(SERIAL_DELTA):.1f}% to +{max(SERIAL_DELTA):.1f}%. "
        "The improvement is remarkably uniform, indicating the optimization applies across all "
        "recall operating points.",
        italic=True)

    # ── QPS vs Recall ──
    add_heading(doc, "QPS vs Recall — Serial", level=1)
    add_chart(doc, chart_qps_vs_recall())

    # ── Concurrent QPS ──
    add_heading(doc, "Concurrent QPS — C=32 (perf_opt_2 vs Baseline)", level=1)
    conc_rows = []
    for i in range(len(SV)):
        conc_rows.append([
            str(SV[i]),
            f"{CONC_BASE[i]:,.1f}", f"{CONC_OPT2[i]:,.1f}", f"+{CONC_DELTA[i]:.1f}%",
        ])
    add_table(doc, ["SV", "Baseline QPS", "perf_opt_2 QPS", "Δ%"], conc_rows)
    doc.add_paragraph()
    add_chart(doc, chart_conc_qps())
    add_chart(doc, chart_conc_delta())

    avg_conc = sum(CONC_DELTA) / len(CONC_DELTA)
    add_para(doc,
        f"Under C=32 concurrency, perf_opt_2 delivers +{avg_conc:.1f}% average QPS improvement, "
        f"ranging from +{min(CONC_DELTA):.1f}% to +{max(CONC_DELTA):.1f}%. The gains are "
        "positive across all search volumes.",
        italic=True)

    # ── P99 Latency ──
    add_heading(doc, "P99 Latency — Serial (perf_opt_2 vs Baseline)", level=1)
    p99_rows = []
    for i in range(len(SV)):
        p99_rows.append([
            str(SV[i]),
            f"{P99_BASE[i]:.3f}", f"{P99_OPT2[i]:.3f}", f"{P99_DELTA[i]:+.1f}%",
        ])
    add_table(doc, ["SV", "Baseline P99 (ms)", "perf_opt_2 P99 (ms)", "Δ%"], p99_rows)
    doc.add_paragraph()
    add_chart(doc, chart_p99_improvement())
    add_chart(doc, chart_p99_vs_recall())

    avg_p99 = sum([-d for d in P99_DELTA]) / len(P99_DELTA)
    add_para(doc,
        f"P99 tail latency is reduced by an average of −{avg_p99:.1f}% across all search volumes, "
        f"with the largest reduction at sv=20 (−24.2%) and the smallest at sv=400 (−13.8%). "
        "The consistent reduction across all SVs mirrors the QPS improvement pattern.",
        italic=True)

    # ── Page Faults ──
    add_heading(doc, "Page Fault Analysis", level=1)
    add_table(doc,
        ["Metric", "Baseline", "perf_opt_2", "Change"],
        [
            ["Total minor fault delta", f"{FAULTS_BASE:,}", f"{FAULTS_OPT2:,}", "−77.9%"],
            ["Total major fault delta", "0", "0", "(no change)"],
        ])
    doc.add_paragraph()
    add_chart(doc, chart_page_faults(), width=5.0)

    add_para(doc,
        "Under perf profiling (single query batch, sv=50), minor faults dropped from 2,234 "
        "(perf_opt_1 without batch_release) to 113 (perf_opt_2), a 94.9% reduction — confirming "
        "that the index caching eliminates nearly all per-scan allocation faults.",
        italic=True)

    # ── Component Contribution ──
    add_heading(doc, "Component Contribution", level=1)
    add_table(doc,
        ["Component", "Serial QPS Gain", "Page Fault Reduction"],
        [
            ["batch_loop_prefetch", "+18–22%", "—"],
            ["prealloc_neigh", "+2–3%", "—"],
            ["cache-index-across-scans", "~0% serial, +4–5% concurrent", "−75% to −78%"],
        ])
    doc.add_paragraph()
    add_chart(doc, chart_component_contribution())

    add_para(doc,
        "The combined effect (~+21% serial) is roughly additive, confirming the three optimizations "
        "are orthogonal. batch_loop_prefetch is the primary serial QPS driver, while "
        "cache-index-across-scans is the primary page fault reducer and concurrent QPS booster.",
        italic=True)

    # ── Conclusion ──
    add_heading(doc, "Conclusion", level=1)
    add_para(doc,
        "When combined in the perf_opt_2 branch, the three optimizations together deliver "
        "+21% serial QPS, +6.5% concurrent QPS (C=32), −18% P99 latency, and −78% page faults "
        "vs baseline — with recall unchanged.")

    add_table(doc,
        ["Metric", "Cache-only", "Combined (perf_opt_2)"],
        [
            ["Search-phase page faults", "−75.7%", "−77.9% (total)"],
            ["Serial QPS", "Within noise (±1.3%)", "+21.1% avg"],
            ["Concurrent QPS (C=32)", "+2–5% (sv ≤ 100)", "+6.5% avg"],
            ["P99 latency", "−2–10% (concurrent)", "−17.8% avg (serial)"],
            ["Code change", "+104/−12 (2 files)", "+552/−25 (15 files)"],
        ])

    return doc

# ── main ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    out_path = os.path.join(script_dir, "perf_opt_2_combined.docx")
    doc = build_doc()
    doc.save(out_path)
    size_kb = os.path.getsize(out_path) / 1024
    n_charts = 9
    print(f"Generated: {out_path} ({size_kb:.0f} KB, {n_charts} charts)")
