#!/usr/bin/env python3
"""
Generate executive summary Word document consolidating all benchmark and profiling findings.
Focus: Round 3 VM-PG-Rel (release build) data, with profiling root causes and optimization plans.
"""

from docx import Document
from docx.shared import Inches, Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
import os

BASE = os.path.dirname(os.path.abspath(__file__))
PLOTS = os.path.join(BASE, "results_round3_vm3", "plots")

HEADER_COLOR = "1F4E79"
ALT_ROW_COLOR = "D6E4F0"
ACCENT_COLOR = "2E75B6"

def set_cell_shading(cell, color):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shading = tcPr.makeelement(qn("w:shd"), {qn("w:fill"): color, qn("w:val"): "clear"})
    tcPr.append(shading)

def style_header(row, color=HEADER_COLOR):
    for cell in row.cells:
        set_cell_shading(cell, color)
        for p in cell.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for r in p.runs:
                r.font.bold = True
                r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                r.font.size = Pt(8)

def style_body(table, start_row=1):
    for i, row in enumerate(table.rows[start_row:], start_row):
        for cell in row.cells:
            if i % 2 == 0:
                set_cell_shading(cell, ALT_ROW_COLOR)
            for p in cell.paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for r in p.runs:
                    r.font.size = Pt(8)

def tbl(doc, headers, rows):
    t = doc.add_table(rows=1 + len(rows), cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.style = "Table Grid"
    for j, h in enumerate(headers):
        t.rows[0].cells[j].text = h
    style_header(t.rows[0])
    for i, row_data in enumerate(rows):
        for j, val in enumerate(row_data):
            t.rows[i + 1].cells[j].text = str(val)
    style_body(t)
    return t

def heading(doc, text, level=1):
    h = doc.add_heading(text, level=level)
    for r in h.runs:
        r.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
    return h

def img(doc, filename, caption, width=6.0):
    path = os.path.join(PLOTS, filename)
    if os.path.exists(path):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run()
        run.add_picture(path, width=Inches(width))
        cap = doc.add_paragraph(caption)
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for r in cap.runs:
            r.font.size = Pt(8)
            r.font.italic = True
            r.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
    else:
        doc.add_paragraph(f"[Image not found: {filename}]")

def para(doc, text, bold=False, size=10):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.bold = bold
    return p

def bullets(doc, items, size=9):
    for item in items:
        p = doc.add_paragraph(item, style="List Bullet")
        for r in p.runs:
            r.font.size = Pt(size)

# ── Document ────────────────────────────────────────────────────

doc = Document()

title = doc.add_heading("pg_diskann vs pgvector (HNSW) — Performance Summary", level=0)
for r in title.runs:
    r.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)

para(doc, "Consolidated findings from benchmark sweeps and Linux perf profiling", bold=True, size=11)
para(doc, "Dataset: Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)  |  VM: Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM)  |  "
     "PostgreSQL 17.7 — pgvector 0.8.1, pg_diskann 0.6.3", size=8)
doc.add_paragraph()

# ═══════════════════════════════════════════════════════════════
# 1. HEADLINE RESULTS
# ═══════════════════════════════════════════════════════════════

heading(doc, "1. Headline Results (Release Build)", 1)

para(doc, "Benchmark run on PostgreSQL compiled with release flags (-O2). All other parameters "
     "(dataset, index configs, PG tuning) identical to prior rounds.", size=10)

img(doc, "01_recall_vs_qps.png", "Recall vs QPS — HNSW outperforms DiskANN at all recall levels (log scale)", 6.0)

para(doc, "At matched recall (~0.99), the absolute performance numbers are:", size=10)

tbl(doc,
    ["Index", "Search Param", "QPS", "Recall", "P50 (ms)", "P99 (ms)", "vs HNSW"],
    [
        ["HNSW m=32", "ef=100", "263", "0.9915", "3.84", "5.36", "—"],
        ["DiskANN R=32", "L=150", "193", "0.9891", "5.23", "6.60", "1.36× slower"],
        ["DiskANN R=64", "L=75", "191", "0.9921", "5.25", "7.10", "1.38× slower"],
    ])

para(doc, "The HNSW-to-DiskANN gap is 1.36–1.38× at ~0.99 recall. This gap widens at higher recall:", size=9)

tbl(doc,
    ["Recall Target", "HNSW QPS", "DA-R32 QPS", "DA-R64 QPS", "Gap (HNSW/DA-R32)"],
    [
        ["~0.98", "540", "331", "362", "1.63×"],
        ["~0.99", "263", "193", "191", "1.36×"],
        ["~0.995", "141", "96", "101", "1.47×"],
        ["~0.998", "77", "69", "46", "1.12–1.67×"],
        ["~0.999", "61", "—", "33", "1.85×"],
    ])

# ═══════════════════════════════════════════════════════════════
# 2. DID RELEASE BUILD HELP?
# ═══════════════════════════════════════════════════════════════

heading(doc, "2. Impact of Release Build (PG -O2)", 1)

para(doc, "We expected that compiling PostgreSQL with release optimization flags would reduce "
     "the absolute latency gap. Here is what we observed:", size=10)

tbl(doc,
    ["Index", "Param", "Debug QPS", "Release QPS", "Δ QPS", "Debug P50", "Release P50", "Δ P50"],
    [
        ["HNSW", "ef=40", "505", "540", "+7%", "1.97ms", "1.85ms", "-0.12ms"],
        ["HNSW", "ef=100", "250", "263", "+5%", "4.02ms", "3.84ms", "-0.18ms"],
        ["HNSW", "ef=200", "138", "141", "+2%", "7.30ms", "7.17ms", "-0.13ms"],
        ["DA-R32", "L=150", "191", "193", "+1%", "5.28ms", "5.23ms", "-0.05ms"],
        ["DA-R32", "L=400", "70", "69", "-1%", "14.50ms", "14.68ms", "+0.18ms"],
        ["DA-R64", "L=75", "194", "191", "-1%", "5.18ms", "5.25ms", "+0.07ms"],
        ["DA-R64", "L=200", "74", "75", "+1%", "13.57ms", "13.43ms", "-0.14ms"],
    ])

para(doc, "Key observation: Release build improves HNSW by 2–7% but has negligible effect on DiskANN "
     "(±1%). This is because:", size=10, bold=True)

bullets(doc, [
    "HNSW (pgvector) is written in C and compiled directly into the PostgreSQL binary — it benefits "
    "directly from -O2 optimizations (function inlining, loop unrolling, register allocation).",
    "DiskANN (pg_diskann) is written in Rust and compiled separately as pg_diskann.so — it was "
    "already compiled with Rust's release optimizations. The PG release flags only affect the C "
    "buffer manager functions it calls via FFI, not the extension's own hot path.",
    "The 1.39ms P50 gap at ~0.99 recall (5.23ms − 3.84ms = 1.39ms) did NOT shrink with release "
    "build. The gap is structural, not a compiler optimization issue.",
], size=9)

para(doc, "Conclusion: The HNSW-DiskANN performance gap is not caused by debug vs. release compilation. "
     "It is caused by architectural differences identified in the profiling analysis below.", size=10, bold=True)

# ═══════════════════════════════════════════════════════════════
# 3. QPS-RECALL TRADEOFF CHART COMPARISON
# ═══════════════════════════════════════════════════════════════

heading(doc, "3. QPS vs Recall Tradeoff", 1)

para(doc, "The recall-QPS curve below shows the fundamental tradeoff. Both our results and the "
     "independent test (8 cores, 64G RAM) show the same pattern: HNSW above DiskANN at every "
     "recall level, with the gap widening at high recall.", size=10)

img(doc, "01_recall_vs_qps.png", "Our test: Recall vs QPS (32 vCPU, 128G RAM, serial C=1)", 6.0)

bullets(doc, [
    "Both tests confirm HNSW outperforms DiskANN at every recall level.",
    "The gap widens at higher recall — our data shows 1.36× at 0.99 growing to ~1.85× at 0.999.",
    "DiskANN QPS degrades super-linearly: 847 QPS at L=10 → 193 at L=150 → 69 at L=400.",
    "Both indexes collapse in QPS at very high recall (>0.998).",
], size=9)

img(doc, "04_recall_vs_p50.png", "P50 Latency vs Recall — DiskANN latency grows steeper at high recall", 5.5)

# ═══════════════════════════════════════════════════════════════
# 4. ROOT CAUSES FROM PROFILING
# ═══════════════════════════════════════════════════════════════

heading(doc, "4. Profiling Root Causes — Why DiskANN Is Slower", 1)

para(doc, "Three rounds of Linux perf profiling (cpu-clock, page-faults, differential flamegraphs, "
     "wait-event sampling) identified three root causes for the performance gap. "
     "The workload is 100% CPU-bound — zero I/O waits, zero lock waits. All data fits in shared_buffers.", size=10)

heading(doc, "Root Cause #1: Buffer Manager Amplification (dominant)", 2)

para(doc, "DiskANN touches more buffer pages per query than HNSW at equivalent recall. Each buffer "
     "access costs ~35% of CPU (hash lookup + PinBuffer + LWLock).", size=9)

tbl(doc,
    ["Recall", "HNSW Buf/Query", "DA-R32 Buf/Query", "Ratio"],
    [
        ["~0.98", "1,686", "2,314", "1.4×"],
        ["~0.99", "2,928", "4,019", "1.4×"],
        ["~0.997", "2,928", "9,070", "3.1×"],
    ])

bullets(doc, [
    "At ~0.997 recall, DiskANN needs 3.1× the buffer hits of HNSW (9,070 vs 2,928).",
    "Latency tracks buffer count almost perfectly — 3.1× buffers → 3.9× latency.",
    "HNSW co-locates vectors with neighbor lists on the same page (1 read = vector + neighbors). "
    "DiskANN stores them separately (2 reads per hop).",
    "HNSW processes 984 bufs/ms vs DiskANN's 630 bufs/ms (56% efficiency gap) due to Rust FFI overhead.",
], size=9)

heading(doc, "Root Cause #2: Per-Query Heap Allocation (page faults)", 2)

tbl(doc,
    ["Index", "Search Param", "Page Faults (30s)", "Cause"],
    [
        ["HNSW", "ef=200", "~10", "PG palloc (stable)"],
        ["DA-R32", "L=400", "140,763", "NeighborPriorityQueue realloc (39%)"],
        ["DA-R64", "L=200", "161,943", "HashMap reserve_rehash (44%)"],
    ])

bullets(doc, [
    "DiskANN allocates NeighborPriorityQueue and visited-set HashMap dynamically per query.",
    "These grow via realloc/rehash, touching fresh virtual pages → 130K–162K minor faults per 30s.",
    "The deallocation path (cfree → brk → unmap_page_range) unmaps pages that get re-faulted next query.",
    "HNSW uses PG palloc (C memory context) — stable, no page faults.",
], size=9)

heading(doc, "Root Cause #3: Extension Lifecycle Overhead", 2)

bullets(doc, [
    "Tokio async runtime created and destroyed per scan (~0.2% CPU but kernel overhead).",
    "Per-query telemetry emission via ereport.",
    "Individual buffer pin/unpin per neighbor (not batched).",
    "Rust→C FFI boundary crossed ~12,000 times per query (sigsetjmp + thread check each time).",
], size=9)

# ═══════════════════════════════════════════════════════════════
# 5. CPU BREAKDOWN
# ═══════════════════════════════════════════════════════════════

heading(doc, "5. CPU Time Breakdown (Round 3 Profiling)", 1)

para(doc, "Round 3 profiling decomposed CPU time into EXTENSION (pg_diskann code + PG calls it makes), "
     "CORE (diskann library algorithm), and PG (PostgreSQL core) categories:", size=9)

tbl(doc,
    ["Config", "QPS", "EXTENSION", "CORE", "PG", "OTHER"],
    [
        ["DA-R32 SV=150", "169", "74.5%", "21.1%", "3.7%", "0.7%"],
        ["DA-R32 SV=400", "64", "65.2%", "33.2%", "1.4%", "0.2%"],
        ["DA-R64 SV=75", "168", "74.5%", "21.2%", "3.6%", "0.7%"],
        ["DA-R64 SV=200", "69", "65.3%", "32.8%", "1.6%", "0.3%"],
        ["HNSW ef=200", "127", "0.0%", "0.0%", "99.5%", "0.5%"],
    ])

para(doc, "65–75% of DiskANN's CPU is in extension-controlled code (buffer prefetch, read, release, "
     "FFI wrappers). This is the code the pg_diskann team can directly optimize.", size=9, bold=True)

heading(doc, "Top Extension Hotspots", 2)

tbl(doc,
    ["Subcategory", "% CPU", "What It Is"],
    [
        ["Buffer prefetch", "26–29%", "PrefetchSharedBuffer → hash_search"],
        ["Next results / distance", "15–19%", "ANNPager::next_results + AVX-512 cosine"],
        ["Buffer read (data pages)", "11–14%", "ReadBuffer for vector data"],
        ["Neighbor reading logic", "6–7%", "Extension-side neighbor access"],
        ["Buffer release", "3.1–3.3%", "UnlockReleaseBuffer calls"],
        ["Priority queue (CORE)", "6–10%", "NeighborPriorityQueue::insert (sorted array)"],
        ["Visited set (CORE)", "3.5–4.5%", "HashMap + SipHash + rehash"],
    ])

# ═══════════════════════════════════════════════════════════════
# 6. OPTIMIZATION PLAN
# ═══════════════════════════════════════════════════════════════

heading(doc, "6. Optimization Plan — How We Are Addressing This", 1)

para(doc, "Based on the profiling data, we have identified concrete optimizations prioritized by "
     "estimated impact. These target the actual measured bottlenecks, not theoretical concerns.", size=10)

heading(doc, "Priority 0 — High Impact (extension code changes)", 2)

tbl(doc,
    ["#", "Optimization", "Target", "Est. Impact", "Effort", "Where"],
    [
        ["1", "Pre-allocate priority queue + visited set", "130K+ page faults/30s", "Eliminate page faults", "Low", "Upstream (diskann lib)"],
        ["2", "Reduce PrefetchSharedBuffer calls", "26–29% CPU", "5–10% CPU reduction", "Medium", "Extension (pg_diskann)"],
        ["3", "Batch buffer pin/unpin", "14–17% CPU", "3–5% CPU reduction", "Medium", "Extension (pg_diskann)"],
        ["4", "Pre-allocate neighbor list Vec", "0.6–0.8% + page faults", "0.5–1% + fewer faults", "Low", "Extension (pg_diskann)"],
        ["5", "Fix amcostestimate for multiple indexes", "Correctness bug", "Correct index selection", "Low", "Extension (pg_diskann)"],
    ])

heading(doc, "Priority 1 — Medium Impact (design changes)", 2)

tbl(doc,
    ["#", "Optimization", "Target", "Est. Impact", "Effort", "Where"],
    [
        ["6", "Pre-size HashMap + replace SipHash with FxHash", "3.5–4.5% CPU", "2–3% reduction", "Low-Med", "Upstream (diskann lib)"],
        ["7", "Pool/reuse SearchScratch + Tokio runtime", "Per-scan alloc overhead", "Reduce page faults", "Medium", "Both"],
        ["8", "C shim for hot buffer loop", "56% bufs/ms gap vs HNSW", "Up to 30% latency reduction", "High", "Extension (pg_diskann)"],
        ["9", "Eliminate redundant TOAST fetch (NoQuantizer)", "0.4–1.0% CPU", "0.4–1.0% reduction", "Med-High", "Extension (pg_diskann)"],
    ])

heading(doc, "Priority 2 — Longer Term", 2)

tbl(doc,
    ["#", "Optimization", "Target", "Est. Impact", "Where"],
    [
        ["10", "Page layout co-location (vectors near neighbors)", "Buffer locality", "Potentially large", "Extension"],
        ["11", "Quantization (SQ/PQ) for reduced buffer footprint", "Buffer count", "2–4× fewer pages", "Both"],
        ["12", "Async/deferred telemetry", "Tail latency", "Minimal CPU", "Extension"],
    ])

# ═══════════════════════════════════════════════════════════════
# 7. EXPECTED OUTCOME
# ═══════════════════════════════════════════════════════════════

heading(doc, "7. Expected Outcome After Optimizations", 1)

para(doc, "If the P0 + P1 optimizations are implemented:", size=10)

tbl(doc,
    ["Metric", "Current", "After P0+P1 (estimated)", "Notes"],
    [
        ["DA-R32 QPS at ~0.99 recall", "193", "~280–350", "Reduce buffer calls + eliminate page faults"],
        ["DA-R64 QPS at ~0.99 recall", "191", "~270–340", "Same optimizations"],
        ["HNSW/DiskANN gap", "1.36×", "~1.0–1.2×", "Close to parity at moderate recall"],
        ["Page faults per 30s", "130K–162K", "~0", "Pre-allocation eliminates all"],
        ["Buffer efficiency (bufs/ms)", "630", "~800–900", "C shim closes gap with HNSW's 984"],
    ])

para(doc, "The P0 items (pre-allocation, prefetch reduction, buffer batching) are low-to-medium effort "
     "and address 70%+ of the measured overhead. The C shim (P1) is higher effort but would close the "
     "remaining buffer efficiency gap with HNSW.", size=9)

para(doc, "After these fixes, areas of improvement will shift from buffer manager overhead to algorithm "
     "efficiency — at that point, quantization and page layout optimization become the next targets.",
     size=10, bold=True)

# ═══════════════════════════════════════════════════════════════
# 8. CONCURRENT SCALING
# ═══════════════════════════════════════════════════════════════

heading(doc, "8. Concurrent Scaling", 1)

para(doc, "Multi-client throughput shows both indexes scale well up to 32 vCPUs:", size=10)

img(doc, "09_concurrent_qps.png", "Concurrent QPS by concurrency level", 6.0)

tbl(doc,
    ["Index", "Param", "C=1 QPS", "C=8 QPS", "C=16 QPS", "C=32 QPS", "Scale"],
    [
        ["HNSW m32", "ef=100", "253", "1,763", "3,468", "6,624", "26×"],
        ["DA-R32", "L=150", "190", "1,442", "2,823", "4,563", "24×"],
        ["DA-R64", "L=75", "195", "1,483", "2,928", "4,631", "24×"],
    ])

img(doc, "10_concurrent_scaling.png", "Scaling efficiency — both plateau at C=32 (all vCPUs saturated)", 5.5)
img(doc, "13_da_advantage_vs_concurrency.png", "DiskANN relative advantage vs concurrency level", 5.5)

bullets(doc, [
    "Both HNSW and DiskANN scale ~24–26× from C=1 to C=32 — excellent linear scaling.",
    "HNSW peaks at ~6,600 QPS (C=32, ef=100) vs DiskANN R32's ~4,600 QPS at ~0.99 recall.",
    "The HNSW/DiskANN gap ratio remains consistent under concurrency — the bottleneck is per-query, not contention-related.",
], size=9)

# ═══════════════════════════════════════════════════════════════
# 9. ADDITIONAL LATENCY PLOTS
# ═══════════════════════════════════════════════════════════════

heading(doc, "9. Latency Percentile Analysis", 1)

img(doc, "08_combined_latency.png", "Combined latency percentiles (P50/P95/P99/P99.9) vs recall", 6.0)
img(doc, "06_recall_vs_p99.png", "Recall vs P99 latency — DiskANN tail latency grows faster", 5.5)

# ═══════════════════════════════════════════════════════════════
# SAVE
# ═══════════════════════════════════════════════════════════════

out = os.path.join(BASE, "Performance_Summary_Report.docx")
doc.save(out)
print(f"Saved: {out}")
print(f"Size:  {os.path.getsize(out) / 1024:.0f} KB")
