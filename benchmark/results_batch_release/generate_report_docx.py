#!/usr/bin/env python3
"""Generate report_batch_release.docx from the batch release benchmark data."""

import io
import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

# ── Colour palette ──────────────────────────────────────────────────
BLUE   = RGBColor(0x1F, 0x77, 0xB4)
ORANGE = RGBColor(0xFF, 0x7F, 0x0E)
GREEN  = RGBColor(0x2C, 0xA0, 0x2C)
RED    = RGBColor(0xD6, 0x27, 0x28)
PURPLE = RGBColor(0x94, 0x67, 0xBD)
GREY   = RGBColor(0x7F, 0x7F, 0x7F)
WHITE  = RGBColor(0xFF, 0xFF, 0xFF)
DARK   = RGBColor(0x33, 0x33, 0x33)

HEX_BLUE   = '#1f77b4'
HEX_ORANGE = '#ff7f0e'
HEX_GREEN  = '#2ca02c'
HEX_RED    = '#d62728'
HEX_PURPLE = '#9467bd'
HEX_GREY   = '#7f7f7f'

OUT_DIR = os.path.dirname(os.path.abspath(__file__))

# ── Data ────────────────────────────────────────────────────────────
L_VALUES = [10, 20, 30, 50, 75, 100, 150, 200, 300, 400]

# Serial R32
R32_BASE_QPS = [826.0, 656.9, 555.1, 422.3, 327.4, 264.5, 186.7, 143.7, 93.1, 67.4]
R32_BR_QPS   = [910.8, 736.6, 609.6, 468.1, 360.2, 288.9, 209.1, 160.8, 105.6, 76.2]
R32_BASE_R   = [0.8900, 0.9274, 0.9464, 0.9657, 0.9772, 0.9830, 0.9886, 0.9916, 0.9943, 0.9953]
R32_BR_R     = [0.8930, 0.9342, 0.9524, 0.9686, 0.9775, 0.9829, 0.9891, 0.9908, 0.9941, 0.9953]

# Serial R64
R64_BASE_QPS = [527.2, 407.7, 342.3, 250.1, 186.1, 146.6, 98.1, 72.5, 44.7, 31.9]
R64_BR_QPS   = [581.0, 454.3, 368.1, 273.5, 201.4, 160.8, 104.9, 78.1, 49.7, 35.2]
R64_BASE_R   = [0.9477, 0.9716, 0.9820, 0.9895, 0.9920, 0.9933, 0.9964, 0.9971, 0.9986, 0.9988]
R64_BR_R     = [0.9466, 0.9724, 0.9823, 0.9893, 0.9924, 0.9937, 0.9970, 0.9975, 0.9985, 0.9988]

# Concurrent R32 C=32
R32_C_BASE_QPS = [10295, 10402, 10030, 7966, 6936, 5932, 4611, 3435, 2234, 1551]
R32_C_BR_QPS   = [12243, 12074, 10808, 8914, 7411, 6259, 4980, 3748, 2489, 1779]

# Concurrent R64 C=32
R64_C_BASE_QPS = [9638, 8114, 7069, 5839, 4566, 3448, 2301, 1601, 977, 662]
R64_C_BR_QPS   = [10725, 8864, 7763, 6430, 4985, 3768, 2554, 1849, 1145, 789]

# CPU profile R32 sv150
CPU_R32_150_CATS = [
    'search_buffer_prefetch', 'CORE::search_priority_queue',
    'search_next_results', 'search_buffer_read_data',
    'search_get_neighbors_logic', 'search_buffer_release',
    'search_ffi_sigsetjmp', 'search_buffer_read_neighbors',
    'search_buffer_lwlock', 'search_neighbor_list_realloc',
]
CPU_R32_150_BASE = [23.65, 23.47, 18.12, 13.16, 7.13, 3.74, 0.67, 1.34, 1.00, 0.94]
CPU_R32_150_BR   = [22.01, 23.04, 18.38, 13.19, 7.33, 2.21, 3.17, 1.38, 1.11, 0.84]

# Branch comparison
BRANCH_LABELS = ['zero_copy\n_buffer', 'full_buffer\n_shim', 'batch_read\nv1', 'batch_read\nv2', 'batch\n_release']
BRANCH_SERIAL_R32 = [3.5, 2.9, -22.2, -10.4, 11.3]
BRANCH_SERIAL_R64 = [-0.2, 10.0, -27.5, -12.2, 9.3]
BRANCH_C32_R32    = [1.0, -7.2, -30.6, -12.3, 11.0]
BRANCH_C32_R64    = [0.5, -0.6, -32.9, -14.2, 12.2]


# ── Helper functions ────────────────────────────────────────────────
def add_heading(doc, text, level=1):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = DARK
    return h

def add_para(doc, text, bold=False, italic=False, size=Pt(10)):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    run.italic = italic
    run.font.size = size
    run.font.color.rgb = DARK
    return p

def add_bullet(doc, text, bold_prefix=""):
    p = doc.add_paragraph(style='List Bullet')
    if bold_prefix:
        r = p.add_run(bold_prefix)
        r.bold = True
        r.font.size = Pt(10)
        r.font.color.rgb = DARK
        r2 = p.add_run(text)
        r2.font.size = Pt(10)
        r2.font.color.rgb = DARK
    else:
        r = p.add_run(text)
        r.font.size = Pt(10)
        r.font.color.rgb = DARK
    return p

def make_table(doc, headers, rows, col_widths=None):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = 'Light Shading Accent 1'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = ''
        p = cell.paragraphs[0]
        run = p.add_run(h)
        run.bold = True
        run.font.size = Pt(9)
        run.font.color.rgb = WHITE
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = table.rows[r_idx + 1].cells[c_idx]
            cell.text = ''
            p = cell.paragraphs[0]
            run = p.add_run(str(val))
            run.font.size = Pt(9)
            run.font.color.rgb = DARK
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if col_widths:
        for i, w in enumerate(col_widths):
            for row in table.rows:
                row.cells[i].width = Cm(w)
    return table

def fig_to_stream(fig, dpi=180):
    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=dpi, bbox_inches='tight')
    buf.seek(0)
    plt.close(fig)
    return buf

def add_figure(doc, fig, width=Inches(5.8), caption=None):
    stream = fig_to_stream(fig)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(stream, width=width)
    if caption:
        cp = doc.add_paragraph()
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = cp.add_run(caption)
        run.italic = True
        run.font.size = Pt(8)
        run.font.color.rgb = RGBColor(0x7F, 0x7F, 0x7F)

def pct_change(base, new):
    return [(n - b) / b * 100 for b, n in zip(base, new)]


# ── Chart 1: Serial QPS comparison (R32 + R64) ─────────────────────
def chart_serial_qps():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    # R32
    ax1.plot(L_VALUES, R32_BASE_QPS, 'o-', color=HEX_GREY, linewidth=2, markersize=5, label='Baseline (main)')
    ax1.plot(L_VALUES, R32_BR_QPS, 's-', color=HEX_GREEN, linewidth=2, markersize=5, label='Batch Release')
    ax1.set_xlabel('Search List Size (L)', fontsize=10)
    ax1.set_ylabel('QPS (queries/sec)', fontsize=10)
    ax1.set_title('diskann_r32 — Serial QPS', fontsize=12, fontweight='bold')
    ax1.legend(fontsize=9)
    ax1.grid(alpha=0.3)
    ax1.set_axisbelow(True)

    # R64
    ax2.plot(L_VALUES, R64_BASE_QPS, 'o-', color=HEX_GREY, linewidth=2, markersize=5, label='Baseline (main)')
    ax2.plot(L_VALUES, R64_BR_QPS, 's-', color=HEX_GREEN, linewidth=2, markersize=5, label='Batch Release')
    ax2.set_xlabel('Search List Size (L)', fontsize=10)
    ax2.set_ylabel('QPS (queries/sec)', fontsize=10)
    ax2.set_title('diskann_r64 — Serial QPS', fontsize=12, fontweight='bold')
    ax2.legend(fontsize=9)
    ax2.grid(alpha=0.3)
    ax2.set_axisbelow(True)

    fig.suptitle('Serial Query Performance (C=1)', fontsize=14, fontweight='bold', y=1.02)
    fig.tight_layout()
    return fig


# ── Chart 2: % improvement bars ────────────────────────────────────
def chart_pct_improvement():
    r32_pct = pct_change(R32_BASE_QPS, R32_BR_QPS)
    r64_pct = pct_change(R64_BASE_QPS, R64_BR_QPS)

    fig, ax = plt.subplots(figsize=(10, 5))
    x = np.arange(len(L_VALUES))
    w = 0.35

    bars1 = ax.bar(x - w/2, r32_pct, w, label='diskann_r32', color=HEX_ORANGE, edgecolor='white')
    bars2 = ax.bar(x + w/2, r64_pct, w, label='diskann_r64', color=HEX_BLUE, edgecolor='white')

    # Mean lines
    ax.axhline(y=np.mean(r32_pct), color=HEX_ORANGE, linestyle='--', alpha=0.5, linewidth=1)
    ax.axhline(y=np.mean(r64_pct), color=HEX_BLUE, linestyle='--', alpha=0.5, linewidth=1)
    ax.text(len(L_VALUES)-0.5, np.mean(r32_pct)+0.3, f'R32 avg: +{np.mean(r32_pct):.1f}%',
            fontsize=8, color=HEX_ORANGE, ha='right')
    ax.text(len(L_VALUES)-0.5, np.mean(r64_pct)-0.7, f'R64 avg: +{np.mean(r64_pct):.1f}%',
            fontsize=8, color=HEX_BLUE, ha='right')

    ax.set_xlabel('Search List Size (L)', fontsize=11)
    ax.set_ylabel('QPS Improvement (%)', fontsize=11)
    ax.set_title('Serial QPS Improvement — Batch Release vs Baseline', fontsize=13, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(L_VALUES)
    ax.legend(fontsize=9)
    ax.grid(axis='y', alpha=0.3)
    ax.set_axisbelow(True)
    ax.set_ylim(0, max(max(r32_pct), max(r64_pct)) + 3)
    fig.tight_layout()
    return fig


# ── Chart 3: Concurrent QPS ────────────────────────────────────────
def chart_concurrent_qps():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    ax1.plot(L_VALUES, R32_C_BASE_QPS, 'o-', color=HEX_GREY, linewidth=2, markersize=5, label='Baseline')
    ax1.plot(L_VALUES, R32_C_BR_QPS, 's-', color=HEX_GREEN, linewidth=2, markersize=5, label='Batch Release')
    ax1.set_xlabel('Search List Size (L)', fontsize=10)
    ax1.set_ylabel('QPS (queries/sec)', fontsize=10)
    ax1.set_title('diskann_r32 — Concurrent QPS (C=32)', fontsize=12, fontweight='bold')
    ax1.legend(fontsize=9)
    ax1.grid(alpha=0.3)
    ax1.set_axisbelow(True)
    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{int(x):,}'))

    ax2.plot(L_VALUES, R64_C_BASE_QPS, 'o-', color=HEX_GREY, linewidth=2, markersize=5, label='Baseline')
    ax2.plot(L_VALUES, R64_C_BR_QPS, 's-', color=HEX_GREEN, linewidth=2, markersize=5, label='Batch Release')
    ax2.set_xlabel('Search List Size (L)', fontsize=10)
    ax2.set_ylabel('QPS (queries/sec)', fontsize=10)
    ax2.set_title('diskann_r64 — Concurrent QPS (C=32)', fontsize=12, fontweight='bold')
    ax2.legend(fontsize=9)
    ax2.grid(alpha=0.3)
    ax2.set_axisbelow(True)
    ax2.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{int(x):,}'))

    fig.suptitle('Concurrent Query Performance (C=32)', fontsize=14, fontweight='bold', y=1.02)
    fig.tight_layout()
    return fig


# ── Chart 4: Concurrent % improvement ──────────────────────────────
def chart_concurrent_pct():
    r32_pct = pct_change(R32_C_BASE_QPS, R32_C_BR_QPS)
    r64_pct = pct_change(R64_C_BASE_QPS, R64_C_BR_QPS)

    fig, ax = plt.subplots(figsize=(10, 5))
    x = np.arange(len(L_VALUES))
    w = 0.35

    ax.bar(x - w/2, r32_pct, w, label='diskann_r32', color=HEX_ORANGE, edgecolor='white')
    ax.bar(x + w/2, r64_pct, w, label='diskann_r64', color=HEX_BLUE, edgecolor='white')

    ax.axhline(y=np.mean(r32_pct), color=HEX_ORANGE, linestyle='--', alpha=0.5)
    ax.axhline(y=np.mean(r64_pct), color=HEX_BLUE, linestyle='--', alpha=0.5)
    ax.text(len(L_VALUES)-0.5, np.mean(r32_pct)+0.3, f'R32 avg: +{np.mean(r32_pct):.1f}%',
            fontsize=8, color=HEX_ORANGE, ha='right')
    ax.text(len(L_VALUES)-0.5, np.mean(r64_pct)-0.7, f'R64 avg: +{np.mean(r64_pct):.1f}%',
            fontsize=8, color=HEX_BLUE, ha='right')

    ax.set_xlabel('Search List Size (L)', fontsize=11)
    ax.set_ylabel('QPS Improvement (%)', fontsize=11)
    ax.set_title('Concurrent QPS Improvement — Batch Release vs Baseline (C=32)', fontsize=13, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(L_VALUES)
    ax.legend(fontsize=9)
    ax.grid(axis='y', alpha=0.3)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig


# ── Chart 5: CPU profile shift (R32 sv150) ─────────────────────────
def chart_cpu_profile():
    cats = [c.replace('CORE::', '').replace('search_', '') for c in CPU_R32_150_CATS]
    base = CPU_R32_150_BASE
    br = CPU_R32_150_BR

    fig, ax = plt.subplots(figsize=(10, 6))
    y = np.arange(len(cats))
    h = 0.35

    ax.barh(y + h/2, base, h, label='Baseline', color=HEX_GREY, edgecolor='white')
    ax.barh(y - h/2, br, h, label='Batch Release', color=HEX_GREEN, edgecolor='white')

    # Highlight the two key categories
    for i, cat in enumerate(CPU_R32_150_CATS):
        if cat in ('search_buffer_release', 'search_ffi_sigsetjmp'):
            delta = br[i] - base[i]
            sign = '+' if delta > 0 else ''
            color = HEX_RED if delta > 0 else HEX_GREEN
            ax.text(max(base[i], br[i]) + 0.3, y[i],
                    f'{sign}{delta:.2f} pp', fontsize=8, fontweight='bold',
                    va='center', color=color)

    ax.set_yticks(y)
    ax.set_yticklabels(cats, fontsize=9)
    ax.set_xlabel('CPU % (of total query time)', fontsize=11)
    ax.set_title('CPU Profile Shift — R32 sv150', fontsize=13, fontweight='bold')
    ax.legend(fontsize=9, loc='lower right')
    ax.invert_yaxis()
    ax.grid(axis='x', alpha=0.3)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig


# ── Chart 6: search_buffer_release reduction ───────────────────────
def chart_buffer_release_reduction():
    configs = ['R32 sv150', 'R32 sv400', 'R64 sv75', 'R64 sv200']
    base_rel = [3.74, 3.19, 3.43, 3.03]
    br_rel   = [2.21, 1.67, 2.93, 2.20]
    base_ffi = [0.67, 0.49, 0.73, 0.54]
    br_ffi   = [3.17, 2.56, 3.26, 2.76]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 5))
    x = np.arange(len(configs))
    w = 0.35

    # Left: buffer_release
    ax1.bar(x - w/2, base_rel, w, label='Baseline', color=HEX_GREY, edgecolor='white')
    ax1.bar(x + w/2, br_rel, w, label='Batch Release', color=HEX_GREEN, edgecolor='white')
    for i in range(len(configs)):
        delta = br_rel[i] - base_rel[i]
        ax1.text(x[i], max(base_rel[i], br_rel[i]) + 0.1, f'{delta:+.2f}pp',
                ha='center', fontsize=8, fontweight='bold', color=HEX_GREEN)
    ax1.set_ylabel('CPU %', fontsize=10)
    ax1.set_title('search_buffer_release', fontsize=12, fontweight='bold')
    ax1.set_xticks(x)
    ax1.set_xticklabels(configs, fontsize=9)
    ax1.legend(fontsize=8)
    ax1.grid(axis='y', alpha=0.3)
    ax1.set_axisbelow(True)

    # Right: ffi_sigsetjmp
    ax2.bar(x - w/2, base_ffi, w, label='Baseline', color=HEX_GREY, edgecolor='white')
    ax2.bar(x + w/2, br_ffi, w, label='Batch Release', color=HEX_RED, edgecolor='white')
    for i in range(len(configs)):
        delta = br_ffi[i] - base_ffi[i]
        ax2.text(x[i], max(base_ffi[i], br_ffi[i]) + 0.1, f'{delta:+.2f}pp',
                ha='center', fontsize=8, fontweight='bold', color=HEX_RED)
    ax2.set_ylabel('CPU %', fontsize=10)
    ax2.set_title('search_ffi_sigsetjmp', fontsize=12, fontweight='bold')
    ax2.set_xticks(x)
    ax2.set_xticklabels(configs, fontsize=9)
    ax2.legend(fontsize=8)
    ax2.grid(axis='y', alpha=0.3)
    ax2.set_axisbelow(True)

    fig.suptitle('CPU Profile: Buffer Release vs FFI Overhead', fontsize=13, fontweight='bold', y=1.02)
    fig.tight_layout()
    return fig


# ── Chart 7: Branch comparison ──────────────────────────────────────
def chart_branch_comparison():
    fig, ax = plt.subplots(figsize=(10, 5.5))
    x = np.arange(len(BRANCH_LABELS))
    w = 0.2

    ax.bar(x - 1.5*w, BRANCH_SERIAL_R32, w, label='Serial R32', color=HEX_ORANGE, edgecolor='white')
    ax.bar(x - 0.5*w, BRANCH_SERIAL_R64, w, label='Serial R64', color=HEX_BLUE, edgecolor='white')
    ax.bar(x + 0.5*w, BRANCH_C32_R32, w, label='C=32 R32', color=HEX_ORANGE, alpha=0.5, edgecolor='white')
    ax.bar(x + 1.5*w, BRANCH_C32_R64, w, label='C=32 R64', color=HEX_BLUE, alpha=0.5, edgecolor='white')

    ax.axhline(y=0, color='black', linewidth=0.8)
    ax.set_xlabel('Branch', fontsize=11)
    ax.set_ylabel('QPS Change (%)', fontsize=11)
    ax.set_title('Branch Comparison — QPS Change vs Baseline (main)', fontsize=13, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(BRANCH_LABELS, fontsize=9)
    ax.legend(fontsize=8, ncol=2)
    ax.grid(axis='y', alpha=0.3)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig


# ── Chart 8: QPS vs Recall (serial) ────────────────────────────────
def chart_qps_vs_recall():
    fig, ax = plt.subplots(figsize=(9, 6))

    ax.plot(R32_BASE_R, R32_BASE_QPS, 'o-', color=HEX_GREY, linewidth=1.5, markersize=5, label='R32 Baseline', alpha=0.6)
    ax.plot(R32_BR_R, R32_BR_QPS, 's-', color=HEX_ORANGE, linewidth=2, markersize=5, label='R32 Batch Release')
    ax.plot(R64_BASE_R, R64_BASE_QPS, 'o--', color=HEX_GREY, linewidth=1.5, markersize=5, label='R64 Baseline', alpha=0.6)
    ax.plot(R64_BR_R, R64_BR_QPS, 'D-', color=HEX_BLUE, linewidth=2, markersize=5, label='R64 Batch Release')

    ax.set_xlabel('Recall@10', fontsize=11)
    ax.set_ylabel('QPS (queries/sec)', fontsize=11)
    ax.set_title('QPS vs Recall — Serial (C=1)', fontsize=13, fontweight='bold')
    ax.legend(fontsize=9)
    ax.grid(alpha=0.3)
    ax.set_axisbelow(True)
    ax.set_xlim(0.88, 1.0)
    fig.tight_layout()
    return fig


# ── Main document generation ───────────────────────────────────────
def generate():
    doc = Document()

    # ---- Title page ----
    doc.add_paragraph('')
    h = doc.add_heading('Batch Release — Benchmark Report', level=0)
    for run in h.runs:
        run.font.color.rgb = DARK
        run.font.size = Pt(26)

    add_para(doc,
        'Date: March 31, 2026\n'
        'Branch: mehmet/batch_release (1 commit on main)\n'
        'Baseline: main branch (baseline v2, same VM)\n'
        'Status: +10% serial QPS improvement — merge candidate',
        size=Pt(11))

    add_para(doc,
        'VM: pg-diskann-vm-d32v6-auseast-2 (Standard_D32s_v6, 32 vCPU, 128 GB)\n'
        'PostgreSQL 17.7 — pg_diskann 0.7.0, pgvector 0.8.1\n'
        'Dataset: Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)\n'
        'Runs per point: 5 (median taken)',
        size=Pt(10))

    doc.add_page_break()

    # ---- Executive Summary ----
    add_heading(doc, 'Executive Summary', level=1)

    add_para(doc,
        'This branch implements a simpler alternative to the batch ReadBuffer approach: '
        'instead of batching ReadBuffer calls, it defers UnlockReleaseBuffer calls to iteration '
        'boundaries — releasing buffers in bulk rather than one-at-a-time inside the hot loop. '
        'The mechanism uses PgBuffer::into_raw() + mem::forget to extract raw Buffer handles, '
        'collects them in a Vec, and flushes via flush_deferred_buffers() at iteration end or when '
        'hitting BATCH_RELEASE_THRESHOLD (64).', size=Pt(10))

    add_para(doc, 'Result: The optimization delivers a consistent ~10% QPS improvement across '
        'both serial and concurrent workloads:', bold=True, size=Pt(10))

    make_table(doc,
        ['Metric', 'Improvement'],
        [
            ['Serial R32', '+11.3%'],
            ['Serial R64', '+9.3%'],
            ['Concurrent R32 (C=32)', '+11.0%'],
            ['Concurrent R64 (C=32)', '+12.2%'],
        ])

    add_para(doc,
        'CPU profiling shows search_buffer_release drops by 1.0–1.5 pp as expected. '
        'A corresponding increase in search_ffi_sigsetjmp (+2.0–2.5 pp) suggests the flush loop '
        'adds per-call FFI overhead, but the net QPS effect is clearly positive — the deferred '
        'release improves overall throughput despite the CPU profile trade-off.', size=Pt(10))

    doc.add_page_break()

    # ---- Verification ----
    add_heading(doc, 'Verification', level=1)

    make_table(doc,
        ['Check', 'Result'],
        [
            ['VM branch', 'mehmet/batch_release (git branch --show-current)'],
            ['Commit on main', 'ccd173c (feat: batch release)'],
            ['Installed .so MD5', '39999106f4d72b23acfeb733642a6c9a'],
            ['Baseline .so MD5', '92221183a0894952f23d2013dee73791 (main)'],
            ['Build profile', 'release ([optimized])'],
            ['GUC', 'diskann.enable_batch_release = on (default, Userset)'],
        ])

    # ---- What Changed ----
    add_heading(doc, 'What Changed (commit ccd173c)', level=1)
    add_para(doc, '6 files changed, +151/−7 lines. Purely about deferring buffer releases:', size=Pt(10))

    add_bullet(doc, ' — ENABLE_BATCH_RELEASE GucSetting (bool, default true)', bold_prefix='src/am.rs')
    add_bullet(doc, ' — GUC registration (diskann.enable_batch_release, Userset)', bold_prefix='src/lib.rs')
    add_bullet(doc, ' — PgBuffer::into_raw() via mem::forget', bold_prefix='src/pgrx_extended/buffer.rs')
    add_bullet(doc, ' — BufferedSliceData::into_raw_buffer()', bold_prefix='src/storage/buffered_data.rs')
    add_bullet(doc, ' — VectorWrapper/QuantVecWrapper::into_raw_buffer()', bold_prefix='src/storage/common.rs')
    add_bullet(doc, ' — 3 on_elements_unordered impls + flush_deferred_buffers()', bold_prefix='src/storage/provider.rs')

    add_para(doc,
        'The deferred release pattern: on_elements_unordered collects raw Buffer handles in a Vec '
        'during iteration, then calls flush_deferred_buffers() at iteration end or when hitting the '
        'threshold of 64 buffers. Each buffer is released via pg_sys::UnlockReleaseBuffer().', size=Pt(10))

    # ---- Index Build Times ----
    add_heading(doc, 'Index Build Times', level=1)
    make_table(doc,
        ['Index', 'Baseline', 'Batch Release', 'Change'],
        [
            ['diskann_r32', '292.5s', '268.7s', '−8.1%'],
            ['diskann_r64', '465.2s', '433.1s', '−6.9%'],
        ])
    add_para(doc, 'Build times are from separate sessions and not directly comparable.', italic=True, size=Pt(9))

    doc.add_page_break()

    # ---- Serial Query Performance ----
    add_heading(doc, 'Serial Query Performance (C=1)', level=1)

    add_figure(doc, chart_serial_qps(),
              caption='Figure 1: Serial QPS — Baseline (main) vs Batch Release for both index configurations.')

    add_figure(doc, chart_pct_improvement(),
              caption='Figure 2: Serial QPS improvement (%) by search list size. R32 avg +11.3%, R64 avg +9.3%.')

    add_heading(doc, 'diskann_r32 — Serial', level=2)
    make_table(doc,
        ['L', 'Base QPS', 'BR QPS', 'Change', 'Base R@10', 'BR R@10'],
        [[l, f'{b:.1f}', f'{n:.1f}', f'+{(n-b)/b*100:.1f}%', f'{br:.4f}', f'{nr:.4f}']
         for l, b, n, br, nr in zip(L_VALUES, R32_BASE_QPS, R32_BR_QPS, R32_BASE_R, R32_BR_R)])

    add_heading(doc, 'diskann_r64 — Serial', level=2)
    make_table(doc,
        ['L', 'Base QPS', 'BR QPS', 'Change', 'Base R@10', 'BR R@10'],
        [[l, f'{b:.1f}', f'{n:.1f}', f'+{(n-b)/b*100:.1f}%', f'{br:.4f}', f'{nr:.4f}']
         for l, b, n, br, nr in zip(L_VALUES, R64_BASE_QPS, R64_BR_QPS, R64_BASE_R, R64_BR_R)])

    add_heading(doc, 'QPS vs Recall', level=2)
    add_figure(doc, chart_qps_vs_recall(),
              caption='Figure 3: QPS vs Recall@10 — the batch release Pareto frontier is strictly above baseline.')

    doc.add_page_break()

    # ---- Concurrent Query Performance ----
    add_heading(doc, 'Concurrent Query Performance (C=32)', level=1)

    add_figure(doc, chart_concurrent_qps(),
              caption='Figure 4: Concurrent QPS at C=32 — Baseline vs Batch Release.')

    add_figure(doc, chart_concurrent_pct(),
              caption='Figure 5: Concurrent QPS improvement (%). R32 avg +11.0%, R64 avg +12.2%.')

    add_heading(doc, 'diskann_r32 — Concurrent (C=32)', level=2)
    make_table(doc,
        ['L', 'Base QPS', 'BR QPS', 'Change', 'Base p50', 'BR p50'],
        [[l, f'{b:,}', f'{n:,}', f'+{(n-b)/b*100:.1f}%', f'{bp50:.3f}', f'{np50:.3f}']
         for l, b, n, bp50, np50 in zip(L_VALUES, R32_C_BASE_QPS, R32_C_BR_QPS,
            [2.637,2.712,2.899,3.684,4.315,5.148,6.710,9.165,14.213,20.671],
            [2.302,2.401,2.697,3.298,4.024,4.786,6.116,8.332,12.695,17.902])])

    add_heading(doc, 'diskann_r64 — Concurrent (C=32)', level=2)
    make_table(doc,
        ['L', 'Base QPS', 'BR QPS', 'Change', 'Base p50', 'BR p50'],
        [[l, f'{b:,}', f'{n:,}', f'+{(n-b)/b*100:.1f}%', f'{bp50:.3f}', f'{np50:.3f}']
         for l, b, n, bp50, np50 in zip(L_VALUES, R64_C_BASE_QPS, R64_C_BR_QPS,
            [3.008,3.616,4.216,5.187,6.778,9.044,13.607,19.466,32.300,48.070],
            [2.711,3.321,3.836,4.671,6.163,8.282,12.291,17.055,27.641,40.179])])

    doc.add_page_break()

    # ---- CPU Profiling ----
    add_heading(doc, 'CPU Profiling (perf, cpu-clock)', level=1)

    add_heading(doc, 'Buffer Release vs FFI Overhead', level=2)
    add_figure(doc, chart_buffer_release_reduction(),
              caption='Figure 6: search_buffer_release drops 0.5–1.5 pp while search_ffi_sigsetjmp rises 2.0–2.5 pp.')

    add_heading(doc, 'search_buffer_release — Target Subcategory', level=2)
    make_table(doc,
        ['Config', 'Baseline %', 'Batch Release %', 'Delta'],
        [
            ['R32 sv150', '3.74%', '2.21%', '−1.53 pp'],
            ['R32 sv400', '3.19%', '1.67%', '−1.52 pp'],
            ['R64 sv75', '3.43%', '2.93%', '−0.50 pp'],
            ['R64 sv200', '3.03%', '2.20%', '−0.83 pp'],
        ])

    add_heading(doc, 'search_ffi_sigsetjmp — Unexpected Increase', level=2)
    make_table(doc,
        ['Config', 'Baseline %', 'Batch Release %', 'Delta'],
        [
            ['R32 sv150', '0.67%', '3.17%', '+2.50 pp'],
            ['R32 sv400', '0.49%', '2.56%', '+2.07 pp'],
            ['R64 sv75', '0.73%', '3.26%', '+2.54 pp'],
            ['R64 sv200', '0.54%', '2.76%', '+2.22 pp'],
        ])

    add_heading(doc, 'Full CPU Decomposition — R32 sv150', level=2)
    add_figure(doc, chart_cpu_profile(),
              caption='Figure 7: Full CPU decomposition for R32 sv150. Buffer release drops, FFI overhead rises.')

    make_table(doc,
        ['Subcategory', 'Baseline %', 'Batch Release %', 'Delta'],
        [[c, f'{b:.2f}%', f'{n:.2f}%', f'{n-b:+.2f} pp']
         for c, b, n in zip(CPU_R32_150_CATS, CPU_R32_150_BASE, CPU_R32_150_BR)])

    doc.add_page_break()

    # ---- Branch Comparison ----
    add_heading(doc, 'Comparison with Previous Branches', level=1)

    add_figure(doc, chart_branch_comparison(),
              caption='Figure 8: Branch comparison — batch_release is the only branch with consistent positive results across all metrics.')

    make_table(doc,
        ['Branch', 'Serial R32', 'Serial R64', 'C=32 R32', 'C=32 R64', 'Verdict'],
        [
            ['zero_copy_buffer', '+3.5%', '−0.2%', '+1.0%', '+0.5%', 'Merge candidate'],
            ['full_buffer_shim', '+2.9%', '+10.0%', '−7.2%', '−0.6%', 'Mixed'],
            ['batch_readbuffer v1', '−22.2%', '−27.5%', '−30.6%', '−32.9%', 'Reject'],
            ['batch_readbuffer v2', '−10.4%', '−12.2%', '−12.3%', '−14.2%', 'Reject'],
            ['batch_release', '+11.3%', '+9.3%', '+11.0%', '+12.2%', 'Merge candidate'],
        ])

    doc.add_page_break()

    # ---- Analysis & Recommendations ----
    add_heading(doc, 'Analysis & Recommendations', level=1)

    add_heading(doc, 'CPU Profile vs QPS: Why Both Can Be True', level=2)
    add_para(doc,
        'The CPU profile shows search_buffer_release drops by −1.5 pp while search_ffi_sigsetjmp '
        'rises by +2.5 pp — a net +1 pp overhead. Yet QPS improves by ~10%. This apparent '
        'contradiction is explained by the difference between CPU percentage (relative share) and '
        'throughput (absolute work done):', size=Pt(10))
    add_bullet(doc, 'Deferring releases removes unlock/release from the hot inner loop, improving '
        'instruction cache locality and reducing branch predictor pressure during the latency-critical '
        'graph traversal')
    add_bullet(doc, 'The flush loop runs on a cold path between hops, where the extra FFI overhead '
        'has less impact on overall pipeline efficiency')
    add_bullet(doc, 'Under concurrent load (C=32), batching reduces per-buffer lock contention in '
        'the buffer manager, explaining the +11–12% concurrent improvement')

    add_heading(doc, 'Further Optimization Opportunities', level=2)
    add_bullet(doc, ' — Instead of calling UnlockReleaseBuffer N times in a loop, add a single C '
        'function that takes an array of Buffer handles and releases them all within one FFI call '
        '(similar to the batch prefetch shim). This would amortize the sigsetjmp overhead across all '
        '64 buffers.', bold_prefix='1. Batch the FFI crossing itself')
    add_bullet(doc, ' — If the shared lock can be released earlier (before into_raw), the deferred '
        'path only needs the cheaper ReleaseBuffer call.', bold_prefix='2. Use ReleaseBuffer instead of UnlockReleaseBuffer')
    add_bullet(doc, ' — Stack the batch release on top of prealloc_neigh v3 (+2.5%) to see if the '
        'net effect is positive.', bold_prefix='3. Combine with prealloc_neigh')
    add_bullet(doc, ' — The current threshold of 64 may cause flushes mid-iteration. A higher '
        'threshold could reduce flush overhead.', bold_prefix='4. Raise threshold to reduce flush frequency')

    add_heading(doc, 'TL;DR', level=2)
    add_para(doc,
        'Batching buffer releases delivers a consistent ~10% QPS improvement across serial and '
        'concurrent workloads. The deferred release reduces hot-loop overhead and buffer manager '
        'contention. A C shim that batch-releases buffers in a single FFI call could further improve '
        'results by eliminating the per-call sigsetjmp overhead in the flush loop.',
        bold=True, size=Pt(10))

    # ---- Save ----
    out = os.path.join(OUT_DIR, 'report_batch_release.docx')
    doc.save(out)
    sz = os.path.getsize(out)
    print(f'Generated: {out} ({sz/1024:.0f} KB, 8 charts)')
    return out


if __name__ == '__main__':
    generate()
