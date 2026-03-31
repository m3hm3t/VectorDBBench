#!/usr/bin/env python3
"""Generate report_page_faults.docx from the page fault analysis data."""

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

# ── Helper functions ────────────────────────────────────────────────
def add_heading(doc, text, level=1):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = DARK
    return h

def add_paragraph(doc, text, bold=False, italic=False, size=Pt(10)):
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
    # Header
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = ''
        p = cell.paragraphs[0]
        run = p.add_run(h)
        run.bold = True
        run.font.size = Pt(9)
        run.font.color.rgb = WHITE
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    # Rows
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
        run.font.color.rgb = GREY


# ── Chart 1: Page faults by config (bar chart) ─────────────────────
def chart_page_faults_by_config():
    labels = [
        'HNSW\nef=40', 'HNSW\nef=100', 'HNSW\nef=200',
        'DA R32\nL=75', 'DA R32\nL=150', 'DA R32\nL=400',
        'DA R64\nL=30', 'DA R64\nL=75', 'DA R64\nL=200'
    ]
    faults = [3, 11, 9, 4, 1398, 10185, 0, 0, 88809]
    colors = [HEX_BLUE]*3 + [HEX_ORANGE]*3 + [HEX_RED]*3

    fig, ax = plt.subplots(figsize=(10, 5))
    bars = ax.bar(labels, faults, color=colors, edgecolor='white', linewidth=0.5)

    # Annotate bars
    for bar, val in zip(bars, faults):
        if val > 0:
            y = bar.get_height()
            label = f'{val:,}'
            ax.text(bar.get_x() + bar.get_width()/2, y, label,
                    ha='center', va='bottom', fontsize=8, fontweight='bold')

    ax.set_ylabel('Page Faults (15-second window)', fontsize=11)
    ax.set_title('Page Faults: HNSW vs DiskANN by Configuration', fontsize=13, fontweight='bold')
    ax.set_yscale('symlog', linthresh=10)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{int(x):,}'))
    ax.grid(axis='y', alpha=0.3)
    ax.set_axisbelow(True)

    # Legend
    from matplotlib.patches import Patch
    legend_elements = [
        Patch(facecolor=HEX_BLUE, label='HNSW (pgvector)'),
        Patch(facecolor=HEX_ORANGE, label='DiskANN R=32'),
        Patch(facecolor=HEX_RED, label='DiskANN R=64'),
    ]
    ax.legend(handles=legend_elements, loc='upper left', fontsize=9)

    fig.tight_layout()
    return fig


# ── Chart 2: Page fault source breakdown (stacked bar) ─────────────
def chart_fault_source_breakdown():
    configs = ['DA R=64\nL=200', 'DA R=32\nL=400']
    npq_realloc = [44.22, 39.11]
    hashset_rehash = [22.92, 37.25]
    libc_other = [12.15, 6.47]
    other = [100 - 44.22 - 22.92 - 12.15, 100 - 39.11 - 37.25 - 6.47]

    fig, ax = plt.subplots(figsize=(8, 5))
    x = np.arange(len(configs))
    w = 0.5

    b1 = ax.bar(x, npq_realloc, w, label='NeighborPriorityQueue realloc', color=HEX_RED)
    b2 = ax.bar(x, hashset_rehash, w, bottom=npq_realloc, label='HashSet reserve_rehash', color=HEX_ORANGE)
    b3 = ax.bar(x, libc_other, w,
                bottom=[a+b for a,b in zip(npq_realloc, hashset_rehash)],
                label='libc malloc/realloc (other)', color=HEX_BLUE)
    b4 = ax.bar(x, other, w,
                bottom=[a+b+c for a,b,c in zip(npq_realloc, hashset_rehash, libc_other)],
                label='Scan setup/teardown + other', color=HEX_GREY)

    # Annotate each segment
    for i in range(len(configs)):
        vals = [npq_realloc[i], hashset_rehash[i], libc_other[i], other[i]]
        bottoms = [0, npq_realloc[i], npq_realloc[i]+hashset_rehash[i],
                   npq_realloc[i]+hashset_rehash[i]+libc_other[i]]
        for v, b in zip(vals, bottoms):
            if v > 5:
                ax.text(x[i], b + v/2, f'{v:.1f}%', ha='center', va='center',
                        fontsize=9, fontweight='bold', color='white')

    ax.set_ylabel('% of Total Page Faults', fontsize=11)
    ax.set_title('Page Fault Source Attribution', fontsize=13, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(configs, fontsize=11)
    ax.legend(loc='upper right', fontsize=8)
    ax.set_ylim(0, 105)
    fig.tight_layout()
    return fig


# ── Chart 3: Faults scale with search list size ────────────────────
def chart_faults_vs_search_list():
    # R=32 configs
    l_r32 = [75, 150, 400]
    f_r32 = [4, 1398, 10185]
    # R=64 configs
    l_r64 = [30, 75, 200]
    f_r64 = [0.5, 0.5, 88809]  # 0.5 for log scale display (actually 0)

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(l_r32, f_r32, 's-', color=HEX_ORANGE, linewidth=2, markersize=8, label='DiskANN R=32')
    ax.plot(l_r64, f_r64, 'D-', color=HEX_RED, linewidth=2, markersize=8, label='DiskANN R=64')

    # HNSW baseline
    ax.axhline(y=10, color=HEX_BLUE, linestyle='--', linewidth=1.5, alpha=0.7, label='HNSW baseline (~10)')

    # Annotate key points
    for l, f in zip(l_r32, f_r32):
        if f > 10:
            ax.annotate(f'{f:,}', (l, f), textcoords="offset points",
                       xytext=(0, 12), ha='center', fontsize=8, fontweight='bold')
    ax.annotate('88,809', (200, 88809), textcoords="offset points",
               xytext=(0, 12), ha='center', fontsize=8, fontweight='bold', color=HEX_RED)

    ax.set_xlabel('Search List Size (L)', fontsize=11)
    ax.set_ylabel('Page Faults (15-second window)', fontsize=11)
    ax.set_title('Page Faults Scale Super-Linearly with Search List Size', fontsize=13, fontweight='bold')
    ax.set_yscale('symlog', linthresh=10)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{int(x):,}'))
    ax.legend(fontsize=9)
    ax.grid(alpha=0.3)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig


# ── Chart 4: Per-query page faults ─────────────────────────────────
def chart_per_query_faults():
    configs = ['DA R=64, L=200', 'DA R=32, L=400']
    total_faults = [161943, 140763]
    qps = [145.7, 71.5]
    per_query = [f/q for f, q in zip(total_faults, [4371, 2144])]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4.5))

    # Left: total faults
    bars1 = ax1.bar(configs, total_faults, color=[HEX_RED, HEX_ORANGE], edgecolor='white')
    for bar, val in zip(bars1, total_faults):
        ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height(),
                f'{val:,}', ha='center', va='bottom', fontsize=10, fontweight='bold')
    ax1.set_ylabel('Total Page Faults (30s)', fontsize=10)
    ax1.set_title('Total Page Faults', fontsize=12, fontweight='bold')
    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{int(x):,}'))

    # Right: per-query faults
    bars2 = ax2.bar(configs, per_query, color=[HEX_RED, HEX_ORANGE], edgecolor='white')
    for bar, val in zip(bars2, per_query):
        ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height(),
                f'{val:.1f}', ha='center', va='bottom', fontsize=10, fontweight='bold')
    ax2.set_ylabel('Page Faults per Query', fontsize=10)
    ax2.set_title('Per-Query Page Faults', fontsize=12, fontweight='bold')

    fig.suptitle('Page Fault Volume (30-second perf record)', fontsize=13, fontweight='bold', y=1.02)
    fig.tight_layout()
    return fig


# ── Chart 5: Alloc-fault-unmap cycle diagram ───────────────────────
def chart_lifecycle_diagram():
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 8)
    ax.axis('off')

    # Title
    ax.text(5, 7.7, 'Per-Scan Allocate → Fault → Unmap Cycle', ha='center',
            fontsize=14, fontweight='bold', color='#333333')

    # Three phases
    phases = [
        (1.5, 5.5, 'beginscan\n(allocate)', HEX_GREEN,
         ['DiskANNIndex::new()', 'SearchScratch::new()', 'malloc → brk()',
          'Kernel maps pages', '→ ~100 KB allocated']),
        (5.0, 5.5, 'amgettuple\n(search)', HEX_BLUE,
         ['Vec grows: realloc()', 'HashSet grows: rehash()',
          'Each new page → fault', 'exc_page_fault handler',
          '→ 37–66 faults/query']),
        (8.5, 5.5, 'endscan\n(destroy)', HEX_RED,
         ['drop(SearchScratch)', 'cfree → brk(shrink)',
          'unmap_page_range()', 'zap_pte_range()',
          'flush_tlb → hyperv IPI']),
    ]

    for x, y, title, color, items in phases:
        # Box
        bbox = dict(boxstyle='round,pad=0.3', facecolor=color, alpha=0.15, edgecolor=color, linewidth=2)
        ax.text(x, y, title, ha='center', va='center', fontsize=11,
               fontweight='bold', color=color, bbox=bbox)
        # Items
        for i, item in enumerate(items):
            ax.text(x, y - 0.7 - i*0.45, item, ha='center', va='center',
                   fontsize=8, color='#333333', family='monospace')

    # Arrows
    ax.annotate('', xy=(3.3, 5.5), xytext=(2.7, 5.5),
               arrowprops=dict(arrowstyle='->', color='#333333', lw=2))
    ax.annotate('', xy=(6.8, 5.5), xytext=(6.2, 5.5),
               arrowprops=dict(arrowstyle='->', color='#333333', lw=2))

    # Loop arrow at bottom
    ax.annotate('', xy=(1.5, 2.6), xytext=(8.5, 2.6),
               arrowprops=dict(arrowstyle='->', color=HEX_RED, lw=2,
                              connectionstyle='arc3,rad=0.3'))
    ax.text(5.0, 2.0, 'Next query → repeat entire cycle (every scan!)',
           ha='center', fontsize=10, fontweight='bold', color=HEX_RED,
           style='italic')

    # HNSW comparison
    ax.text(5.0, 1.0, 'HNSW: palloc from pre-mapped MemoryContext arena — no brk(), no page faults',
           ha='center', fontsize=9, color=HEX_BLUE, style='italic',
           bbox=dict(boxstyle='round,pad=0.3', facecolor=HEX_BLUE, alpha=0.1, edgecolor=HEX_BLUE))

    fig.tight_layout()
    return fig


# ── Chart 6: CPU breakdown of memory functions ─────────────────────
def chart_memory_cpu_breakdown():
    functions = [
        'memcpy\n(buf→Rust)', 'SipHash\nhash_one', 'HashMap\ninsert',
        'reserve\n_rehash', 'cfree→brk\nunmap', 'malloc→brk\nfault',
        'kernel\npage walks'
    ]
    cpu_pct = [17.6, 1.5, 1.25, 1.25, 0.4, 0.25, 0.75]
    colors = [HEX_BLUE, HEX_PURPLE, HEX_PURPLE, HEX_ORANGE, HEX_RED, HEX_RED, HEX_GREY]

    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.barh(functions, cpu_pct, color=colors, edgecolor='white', height=0.6)

    for bar, val in zip(bars, cpu_pct):
        ax.text(bar.get_width() + 0.15, bar.get_y() + bar.get_height()/2,
               f'{val:.1f}%', ha='left', va='center', fontsize=9, fontweight='bold')

    ax.set_xlabel('CPU % (of total query time)', fontsize=11)
    ax.set_title('Memory-Related CPU Functions (DA R=64, L=75)', fontsize=13, fontweight='bold')
    ax.invert_yaxis()
    ax.grid(axis='x', alpha=0.3)
    ax.set_axisbelow(True)
    ax.set_xlim(0, 20)

    from matplotlib.patches import Patch
    legend_elements = [
        Patch(facecolor=HEX_BLUE, label='Buffer copy'),
        Patch(facecolor=HEX_PURPLE, label='Hash operations'),
        Patch(facecolor=HEX_ORANGE, label='HashSet rehash'),
        Patch(facecolor=HEX_RED, label='Kernel alloc/dealloc'),
        Patch(facecolor=HEX_GREY, label='Kernel page table'),
    ]
    ax.legend(handles=legend_elements, loc='lower right', fontsize=8)

    fig.tight_layout()
    return fig


# ── Chart 7: Solution impact projection ────────────────────────────
def chart_solution_projection():
    stages = ['Current\n(v0.7.0)', 'After P0 #4\n(prealloc Vec)', 'After P0 #1\n(cache index)',
              'After P1 #6\n(foldhash)']
    faults_30s = [162000, 158000, 10, 5]  # approximate
    labels = ['162K', '~158K', '~10', '~5']
    colors = [HEX_RED, HEX_ORANGE, HEX_GREEN, HEX_GREEN]

    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.bar(stages, faults_30s, color=colors, edgecolor='white')

    for bar, label in zip(bars, labels):
        y = bar.get_height()
        if y < 100:
            ax.text(bar.get_x() + bar.get_width()/2, y + 2000, label,
                   ha='center', va='bottom', fontsize=10, fontweight='bold')
        else:
            ax.text(bar.get_x() + bar.get_width()/2, y, label,
                   ha='center', va='bottom', fontsize=10, fontweight='bold')

    # HNSW baseline
    ax.axhline(y=10, color=HEX_BLUE, linestyle='--', linewidth=1.5, alpha=0.7)
    ax.text(3.4, 15, 'HNSW baseline (~10)', fontsize=8, color=HEX_BLUE, style='italic')

    ax.set_ylabel('Page Faults (30-second window)', fontsize=11)
    ax.set_title('Projected Page Fault Reduction', fontsize=13, fontweight='bold')
    ax.set_yscale('symlog', linthresh=100)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f'{int(x):,}'))
    ax.grid(axis='y', alpha=0.3)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig


# ── Main document generation ───────────────────────────────────────
def generate():
    doc = Document()

    # ---- Title page ----
    doc.add_paragraph('')
    doc.add_paragraph('')
    h = doc.add_heading('pg_diskann Page Fault Analysis Report', level=0)
    for run in h.runs:
        run.font.color.rgb = DARK
        run.font.size = Pt(26)

    add_paragraph(doc,
        'Date: March 30, 2026\n'
        'Dataset: Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)\n'
        'VM: Azure Standard_D32s_v6 (Intel Xeon 8573C, 32 vCPU, 128 GB RAM)\n'
        'PostgreSQL 17.7 — pgvector 0.8.1 (HNSW), pg_diskann 0.7.0 (DiskANN)\n'
        'Workload: 100% in-memory (shared_buffers=32 GB, huge_pages=on, jit=off)',
        size=Pt(11))

    doc.add_page_break()

    # ---- Executive Summary ----
    add_heading(doc, 'Executive Summary', level=1)

    add_paragraph(doc,
        'pg_diskann generates 130,000–162,000 minor page faults per 30-second query window — '
        'a 13,000× increase over HNSW\'s ~10 faults. This is the second-largest contributor to '
        'the DiskANN–HNSW performance gap (after per-buffer FFI overhead). All faults are minor '
        '(no disk I/O); the overhead comes from kernel page table manipulation, TLB flushes, and '
        'anonymous page allocation.', size=Pt(10))

    add_paragraph(doc,
        'Three specific allocation patterns account for 85–95% of all page faults:', 
        bold=True, size=Pt(10))
    add_bullet(doc, ' — 39–53% of faults', bold_prefix='NeighborPriorityQueue Vec realloc')
    add_bullet(doc, ' — 15–37% of faults', bold_prefix='HashSet (visited nodes) reserve_rehash')
    add_bullet(doc, ' — teardown kernel overhead', bold_prefix='SearchScratch cfree → brk → unmap_page_range')

    add_paragraph(doc,
        'The root cause is architectural: pg_diskann recreates a DiskANNIndex per scan, defeating '
        'the upstream library\'s ObjectPool<SearchScratch> memory pooling. Each scan allocates, uses, '
        'and frees ~100 KB of working memory, triggering a full kernel alloc→fault→unmap→re-fault cycle.',
        size=Pt(10))

    # ---- Section 1: Measured Data ----
    add_heading(doc, '1. The Page Fault Gap — Measured Data', level=1)

    add_heading(doc, '1.1 perf stat Page-Fault Counts (15-second window)', level=2)
    add_figure(doc, chart_page_faults_by_config(), 
              caption='Figure 1: Page faults by configuration (symlog scale). HNSW: 3–11 faults. DiskANN: 0–88,809.')

    make_table(doc,
        ['Config', 'Page Faults', 'Rate', 'vs HNSW'],
        [
            ['HNSW M=32, ef=40', '3', '0.2/sec', 'baseline'],
            ['HNSW M=32, ef=100', '11', '0.7/sec', 'baseline'],
            ['HNSW M=32, ef=200', '9', '0.6/sec', 'baseline'],
            ['DA R=32, L=75', '4', '0.3/sec', '1×'],
            ['DA R=32, L=150', '1,398', '94/sec', '127×'],
            ['DA R=32, L=400', '10,185', '690/sec', '926×'],
            ['DA R=64, L=30', '0', '0/sec', '0×'],
            ['DA R=64, L=75', '0', '0/sec', '0×'],
            ['DA R=64, L=200', '88,809', '6,020/sec', '8,074×'],
        ])

    add_paragraph(doc,
        'Key observation: HNSW is essentially fault-free at all search parameters (3–11 faults total). '
        'DiskANN page faults scale super-linearly with search list size (L). At low L values (≤75), '
        'faults are near zero — the Rust allocator\'s already-mapped arena suffices. As L increases, '
        'the working set exceeds the mapped arena, triggering new brk() calls and subsequent page faults '
        'on each scan.', size=Pt(10))

    add_heading(doc, '1.2 Page Faults Scale with Search List Size', level=2)
    add_figure(doc, chart_faults_vs_search_list(),
              caption='Figure 2: Page faults scale super-linearly with search list size (L).')

    add_heading(doc, '1.3 perf record — 30-second Profiling Window', level=2)
    add_figure(doc, chart_per_query_faults(),
              caption='Figure 3: Total and per-query page fault counts from 30-second perf page-fault recording.')

    make_table(doc,
        ['Config', 'Total Page Faults', 'QPS', 'Faults/Query'],
        [
            ['DA R=64, L=200', '161,943', '145.7', '37.1'],
            ['DA R=32, L=400', '140,763', '71.5', '65.7'],
        ])

    add_paragraph(doc,
        'At 37–66 page faults per query, each fault costs ~0.5–1 µs in kernel time (page table walk, '
        'TLB invalidation, anonymous page allocation), adding 20–65 µs of overhead per query.',
        size=Pt(10))

    doc.add_page_break()

    # ---- Section 2: Root Cause ----
    add_heading(doc, '2. Root Cause: Per-Scan DiskANNIndex Recreation', level=1)

    add_paragraph(doc,
        'pg_diskann\'s scan lifecycle creates and destroys a DiskANNIndex on every index scan. '
        'The upstream DiskANN library includes ObjectPool<SearchScratch> specifically to avoid this '
        'pattern — pre-allocated search state is borrowed from the pool and returned after each search. '
        'But pg_diskann creates a new DiskANNIndex per scan, so the pool is born, used once, and destroyed, '
        'providing zero pooling benefit.', size=Pt(10))

    add_figure(doc, chart_lifecycle_diagram(),
              caption='Figure 4: The per-scan allocate → fault → unmap cycle that occurs on every query.')

    add_heading(doc, '2.1 The Allocation Sequence', level=2)
    add_paragraph(doc,
        'beginscan: DiskANNIndexScan::begin() → ANNIndexBuilder::build() → new_with_current_thread_runtime() '
        '→ DiskANNIndex::new() → SearchScratch::new() → malloc → brk() → kernel maps anonymous pages',
        size=Pt(9))
    add_paragraph(doc,
        'query execution: amgettuple → search_internal() → NeighborPriorityQueue::insert() → realloc() '
        '[Vec grows, triggers page faults] → HashSet::insert() → reserve_rehash() [HashSet grows, triggers page faults]',
        size=Pt(9))
    add_paragraph(doc,
        'endscan: amendscan → drop(DiskANNIndexScan) → drop(SearchScratch) → cfree → __default_morecore '
        '→ brk() → vms_clear_ptes → unmap_page_range → flush_tlb_mm_range → hyperv_flush_tlb_multi (TLB shootdown)',
        size=Pt(9))

    add_heading(doc, '2.2 HNSW Comparison: Why Zero Faults', level=2)
    add_paragraph(doc,
        'HNSW (pgvector) uses PostgreSQL\'s palloc/pfree memory allocator (MemoryContext system). '
        'This allocates from pre-mapped arenas that persist across queries — no system-level brk() or '
        'mmap() calls occur during normal query execution. The AllocSetReset path releases memory back '
        'to the arena without unmapping kernel pages. HNSW\'s total page faults (3–11 per 15s) '
        'correspond to PostgreSQL housekeeping, not search.', size=Pt(10))

    doc.add_page_break()

    # ---- Section 3: Three Sources ----
    add_heading(doc, '3. The Three Page Fault Sources', level=1)

    add_figure(doc, chart_fault_source_breakdown(),
              caption='Figure 5: Page fault attribution from perf -e page-faults profiling.')

    add_heading(doc, '3.1 Source #1: NeighborPriorityQueue Vec Realloc (39–53%)', level=2)
    make_table(doc,
        ['Config', 'Fraction of Page Faults', 'Samples'],
        [
            ['DA R=64, L=200', '44.22%', '2,220'],
            ['DA R=32, L=400', '39.11%', '1,362'],
        ])
    add_paragraph(doc,
        'The NeighborPriorityQueue backs its data with a Vec<NeighborWithDistance>. The Vec starts empty '
        '(capacity 0) and grows geometrically via realloc as candidates are inserted during graph traversal. '
        'Each realloc may request fresh virtual address space via brk(), and the first write to each new page '
        'triggers a minor page fault. The Vec grows through capacities 0 → 4 → 8 → 16 → 32 → 64 → 128 → 256, '
        'with each expansion potentially touching new pages.', size=Pt(10))

    add_heading(doc, '3.2 Source #2: HashSet reserve_rehash (15–37%)', level=2)
    make_table(doc,
        ['Config', 'Fraction of Page Faults', 'Samples'],
        [
            ['DA R=32, L=400', '37.25%', '1,027'],
            ['DA R=64, L=200', '22.92%', '1,387'],
        ])
    add_paragraph(doc,
        'The SearchScratch contains a HashSet<u32> for tracking visited node IDs. Like the priority queue, '
        'it starts small and rehashes as load factor exceeds threshold (~87.5% for hashbrown). Each rehash '
        'allocates a new, larger backing array and migrates all entries, touching fresh virtual pages. '
        'R=32 shows higher rehash fault share (37% vs 23%) because its narrower graph requires visiting '
        'more nodes.', size=Pt(10))

    add_heading(doc, '3.3 Source #3: SearchScratch Teardown (~10–20%)', level=2)
    add_paragraph(doc,
        'The scan teardown path (drop(SearchScratch) → cfree → brk → unmap_page_range) performs kernel '
        'work including: page table entry clearing (zap_pte_range), TLB shootdown (hyperv_flush_tlb_multi), '
        'page table page reclamation (free_pgtables), physical page return to buddy allocator '
        '(free_pages_and_swap_cache → folios_put_refs → free_unref_folios). Additionally, the Tokio '
        'runtime destruction path (drop(Runtime) → shutdown2 → futex_wake) adds per-scan syscall overhead.',
        size=Pt(10))

    doc.add_page_break()

    # ---- Section 4: CPU Evidence ----
    add_heading(doc, '4. CPU Evidence: Memory Functions in the Hot Path', level=1)

    add_figure(doc, chart_memory_cpu_breakdown(),
              caption='Figure 6: Memory-related CPU functions in DiskANN query execution (R=64, L=75).')

    make_table(doc,
        ['Function', 'CPU %', 'Context'],
        [
            ['libc memcpy', '17.6%', 'Copy vector data shared_buf → Rust heap'],
            ['SipHash hash_one', '1.4–1.6%', 'Visited-node HashSet hashing'],
            ['HashMap insert', '1.1–1.4%', 'Visited-node tracking'],
            ['reserve_rehash', '0.8–1.7%', 'HashSet growth during search'],
            ['cfree → brk → unmap', '0.3–0.5%', 'SearchScratch teardown'],
            ['malloc → brk → fault', '0.2–0.3%', 'SearchScratch allocation'],
            ['kernel page walks', '0.5–1.0%', 'Page table walks, TLB flushes'],
        ])

    add_heading(doc, '4.1 Fixed Cost Dominance', level=2)
    add_paragraph(doc,
        'K-variation analysis shows that 92–97% of query latency is fixed overhead (independent of K), '
        'confirming that the search phase — where page faults occur — dominates total execution time.',
        size=Pt(10))

    make_table(doc,
        ['Config', 'K=1 Latency', 'K=10 Latency', 'Fixed Cost %'],
        [
            ['DA R=32, L=150', '5.04 ms', '5.23 ms', '96.4%'],
            ['DA R=32, L=400', '13.49 ms', '13.89 ms', '97.1%'],
            ['DA R=64, L=75', '4.36 ms', '4.69 ms', '93.0%'],
            ['DA R=64, L=200', '11.59 ms', '12.55 ms', '92.3%'],
        ])

    doc.add_page_break()

    # ---- Section 5: Solutions ----
    add_heading(doc, '5. Solutions', level=1)

    add_figure(doc, chart_solution_projection(),
              caption='Figure 7: Projected page fault reduction from planned optimizations.')

    add_heading(doc, '5.1 P0 #1 — Cache DiskANNIndex Across Scans [NOT STARTED]', level=2)
    add_paragraph(doc, 'Impact: Eliminates all 130K–162K page faults per 30s', bold=True, size=Pt(10))
    add_paragraph(doc,
        'Cache the DiskANNIndex in a thread-local or PG memory context, reusing it across scans '
        'within the same backend connection. This single change:', size=Pt(10))
    add_bullet(doc, 'Enables ObjectPool<SearchScratch> to work — memory stays mapped across scans')
    add_bullet(doc, 'Eliminates Tokio runtime churn — created once, reused')
    add_bullet(doc, 'Keeps Vec capacity across searches — no geometric growth fault sequence')
    add_bullet(doc, 'Keeps HashSet capacity across searches — no reserve_rehash faults')
    add_paragraph(doc, 'Expected: ~0 page faults (matching HNSW), +3–5% QPS.', bold=True, size=Pt(10))

    add_heading(doc, '5.2 P0 #4 — Pre-allocate Neighbor List Vec [COMPLETED]', level=2)
    add_paragraph(doc,
        'Single-line change: Vec::with_capacity(max_neighbors) instead of Vec::new(). '
        'Eliminates per-call realloc for intermediate neighbor list Vec. '
        'Measured: +2.5% serial QPS, +2.7% concurrent QPS. Reduced search_neighbor_list_realloc '
        'by 0.2–0.3 CPU percentage points.', size=Pt(10))

    add_heading(doc, '5.3 P1 #6 — Replace SipHash in Prefetch Dedup HashSet [NOT STARTED]', level=2)
    add_paragraph(doc,
        'Replace std::collections::HashSet (SipHash-1-3) with hashbrown::HashSet (foldhash) in '
        'get_neighbors_internal(). Pre-size to expected capacity. Eliminates per-call allocation '
        'overhead and reduces hash computation cost (~1.4–1.6% CPU → ~0.3%). Expected: +1–2% QPS.',
        size=Pt(10))

    doc.add_page_break()

    # ---- Section 6: Summary ----
    add_heading(doc, '6. Summary', level=1)

    make_table(doc,
        ['Finding', 'Data'],
        [
            ['DiskANN page faults per 30s', '130K–162K'],
            ['HNSW page faults per 30s', '~10'],
            ['Gap', '13,000×'],
            ['Fault type', '100% minor (anonymous page, no I/O)'],
            ['Root cause', 'Per-scan DiskANNIndex recreation'],
            ['Source #1', 'NeighborPriorityQueue Vec realloc (39–53%)'],
            ['Source #2', 'HashSet visited-node rehash (15–37%)'],
            ['Source #3', 'SearchScratch teardown (cfree → brk → unmap)'],
            ['Completed fix', 'Pre-allocate neighbor list Vec (+2.5% QPS)'],
            ['Primary fix needed', 'Cache DiskANNIndex across scans (P0 #1)'],
            ['Expected outcome', '~0 page faults, +3–5% QPS'],
        ],
        col_widths=[5, 10])

    add_paragraph(doc,
        'Kernel functions in the page fault path: exc_page_fault, handle_pte_fault, zap_pte_range, '
        'unmap_page_range, flush_tlb_mm_range, hyperv_flush_tlb_multi, do_anonymous_page, alloc_anon_folio.',
        size=Pt(9), italic=True)

    # ---- Save ----
    out = os.path.join(OUT_DIR, 'report_page_faults.docx')
    doc.save(out)
    sz = os.path.getsize(out)
    print(f'Generated: {out} ({sz/1024:.0f} KB, 7 charts)')
    return out


if __name__ == '__main__':
    generate()
