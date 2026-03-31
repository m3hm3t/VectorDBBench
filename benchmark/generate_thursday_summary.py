#!/usr/bin/env python3
"""Generate Word document from optimization_progress.md."""

import os
import re
from docx import Document
from docx.shared import Inches, Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

MD_PATH = os.path.join(os.path.dirname(__file__), "optimization_progress.md")
OUT_PATH = os.path.join(os.path.dirname(__file__), "pg_diskann_optimization_summary.docx")


def set_narrow_margins(doc):
    for section in doc.sections:
        section.top_margin = Cm(1.5)
        section.bottom_margin = Cm(1.5)
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)


def add_heading(doc, text, level=1):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = RGBColor(0x1B, 0x3A, 0x5C)
    return h


def add_para(doc, text, bold=False, size=10, space_after=4):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    parts = re.split(r'(\*\*.*?\*\*)', text)
    for part in parts:
        if part.startswith('**') and part.endswith('**'):
            run = p.add_run(part[2:-2])
            run.font.size = Pt(size)
            run.bold = True
        else:
            run = p.add_run(part)
            run.font.size = Pt(size)
            run.bold = bold
    return p


def add_bullet(doc, text, size=9):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(2)
    p.clear()
    parts = re.split(r'(\*\*.*?\*\*)', text)
    for part in parts:
        if part.startswith('**') and part.endswith('**'):
            run = p.add_run(part[2:-2])
            run.font.size = Pt(size)
            run.bold = True
        else:
            run = p.add_run(part)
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
                run.font.size = Pt(8)
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = table.rows[r_idx + 1].cells[c_idx]
            cell.text = str(val)
            for p in cell.paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in p.runs:
                    run.font.size = Pt(8)
    return table


def add_opt_item(doc, number, title, status, target, where, effort, problem, fix, impact):
    add_heading(doc, f"#{number} — {title} [{status}]", level=3)
    add_para(doc, f"**Target:** {target}  |  **Where:** {where}  |  **Effort:** {effort}", size=9, space_after=3)
    add_para(doc, f"**Problem:** {problem}", size=9, space_after=3)
    add_para(doc, f"**Fix:** {fix}", size=9, space_after=3)
    add_para(doc, f"**Expected impact:** {impact}", size=9, space_after=6)


def build():
    doc = Document()
    set_narrow_margins(doc)
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

    # TITLE
    title = doc.add_heading("pg_diskann Performance — Observations & Optimization Progress", level=0)
    for run in title.runs:
        run.font.color.rgb = RGBColor(0x1B, 0x3A, 0x5C)
        run.font.size = Pt(18)

    add_para(doc, (
        "March 27, 2026  |  Dataset: Cohere-Medium-1M (768d, cosine, 1M vectors, K=10)\n"
        "VM: Azure Standard_D32s_v6, 32 vCPU, 128 GB  |  PostgreSQL 17.7 — pgvector 0.8.1, pg_diskann 0.6.3"
    ), size=8, space_after=8)

    # 1. OBSERVATIONS
    add_heading(doc, "1. Observations Summary", level=1)
    add_para(doc, (
        "We benchmarked HNSW (pgvector) vs DiskANN (pg_diskann) on the same VM, dataset, "
        "and PostgreSQL configuration, followed by three rounds of Linux perf profiling "
        "(cpu-clock sampling at 999 Hz, page-fault tracing, differential flamegraphs). "
        "All data fits in shared_buffers — queries are served entirely from memory."
    ), size=9, space_after=4)

    add_table(doc,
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

    add_para(doc, "", size=4, space_after=2)
    add_para(doc, "Three profiling-confirmed root causes:", bold=True, size=9, space_after=2)
    add_bullet(doc, "**Per-buffer FFI overhead (largest contributor):** Each Rust→C buffer call adds sigsetjmp + thread check + pgrx wrapper overhead. DiskANN: 630 bufs/ms vs HNSW: 984 bufs/ms (56% gap). At ~4,000 buffer ops per query, this accumulates to the majority of the latency gap.")
    add_bullet(doc, "**Per-query heap allocation (page faults):** Priority queue and visited-set HashMap grow dynamically each query via realloc/rehash, causing 130K–162K minor page faults per 30s. Deallocation unmaps pages that get re-faulted next query.")
    add_bullet(doc, "**Extension lifecycle overhead:** Per-scan Tokio runtime creation/destruction, per-query telemetry via ereport, unbatched buffer pin/unpin — ~12,000 FFI boundary crossings per query.")
    add_para(doc, "Workload is 100% CPU-bound — zero I/O waits, zero lock waits. 65–75% of DiskANN's CPU is in extension-controlled code paths.", size=9, space_after=6)

    # 2. PLAN OVERVIEW
    add_heading(doc, "2. Optimization Plan Overview", level=1)
    add_para(doc, (
        "12 optimizations identified from profiling, targeting both the upstream diskann library (5 items) "
        "and the pg_diskann extension (7 items)."
    ), size=9, space_after=4)

    add_table(doc,
        ["Priority", "Items", "Target CPU / Metric", "Expected Outcome"],
        [
            ["P0 (High)", "#1–#5", "Page faults + 26–29% prefetch + 14–17% buffer ops", "+15–20% QPS, eliminate page faults"],
            ["P1 (Medium)", "#6–#9", "3.5–4.5% visited set + 56% bufs/ms gap + alloc", "+10–15% additional QPS"],
            ["P2 (Long-term)", "#10–#12", "Buffer locality + quantization", "Potential to surpass HNSW"],
        ])
    add_para(doc, "After all P0+P1: estimated ~260–270 QPS at 0.99 recall, ~1.0× (parity with HNSW's 263 QPS).", size=9, space_after=6)

    doc.add_page_break()

    # 3. OPT #1 (DONE)
    add_heading(doc, "3. Optimization #1 — Batch Prefetch + C Shim [COMPLETED]", level=1)
    add_para(doc, "**Addresses:** P0 #2 (Reduce PrefetchSharedBuffer, 26–29% CPU) + P1 #8 (C shim, partial)", size=9, space_after=3)
    add_para(doc, (
        "The separate prefetch pass (28.9% of total CPU) was eliminated by merging prefetch calls "
        "into the neighbor iteration loop via a C shim function. Instead of one Rust→C FFI call per "
        "neighbor per hop, the shim receives a batch of page IDs in a single FFI call and prefetches "
        "them within C. Redundant prefetches for already-cached pages are deduplicated."
    ), size=9, space_after=4)

    add_table(doc,
        ["Metric", "Before", "After", "Change"],
        [
            ["Serial QPS (mean)", "baseline", "+16.2%", "+16.2%"],
            ["Concurrent QPS (mean)", "baseline", "+9.9%", "+9.9%"],
            ["Build time (R=32)", "291.5s", "255.7s", "-12.3%"],
            ["Build time (R=64)", "450.5s", "393.0s", "-12.8%"],
            ["Recall@10", "baseline", "≤±0.003", "unchanged"],
            ["EXTENSION CPU %", "74.5%", "68.8%", "-5.7pp"],
            ["search_buffer_prefetch CPU", "28.9%", "0.0%", "ELIMINATED"],
        ])
    add_para(doc, "", size=4, space_after=2)

    add_table(doc,
        ["Subcategory", "Before", "After", "Change"],
        [
            ["search_buffer_prefetch", "28.9%", "0.0%", "-28.9pp — ELIMINATED"],
            ["search_get_neighbors_logic", "7.4%", "19.6%", "+12.2pp (absorbed inline prefetch)"],
            ["search_next_results", "17.4%", "22.0%", "+4.6pp (inherited batched work)"],
            ["search_buffer_read_data", "12.8%", "15.1%", "+2.3pp (relative increase)"],
        ])
    add_para(doc, "", size=4, space_after=2)
    add_para(doc, "Of the 28.9pp eliminated: ~12pp absorbed into neighbor logic, ~5pp into next_results, ~12pp is genuine CPU savings (the +16% QPS).", size=9, space_after=3)
    add_para(doc, "**Impact on HNSW gap at ~0.99 recall:**", size=9, space_after=2)
    add_bullet(doc, "DA-R32: 193 → 223 QPS — gap narrowed from 1.36× to **1.18×**")
    add_bullet(doc, "DA-R64: 191 → 225 QPS — gap narrowed from 1.38× to **1.17×**")

    doc.add_page_break()

    # 4. REMAINING OPTIMIZATIONS
    add_heading(doc, "4. Remaining Optimizations — Detailed", level=1)
    add_heading(doc, "Priority 0 — High Impact", level=2)

    add_opt_item(doc, 1, "Pre-allocate Priority Queue + Visited Set", "NOT STARTED",
        "130K–162K page faults per 30s",
        "Upstream (diskann lib)", "Low",
        "NeighborPriorityQueue and visited-set HashMap are allocated fresh each query with zero initial capacity. "
        "They grow via realloc/rehash, touching fresh virtual pages. After the query, cfree unmaps pages via brk/unmap_page_range. "
        "The next query re-faults the same pages — 130K–162K minor faults per 30s (vs ~10 for HNSW).",
        "Pre-allocate both data structures with capacity proportional to l_value_search at scan start. "
        "Reuse across queries within the same scan via SearchScratch pooling.",
        "Eliminate 130K–162K page faults/30s. Estimated +2–3% QPS from reduced kernel overhead.")

    add_opt_item(doc, 3, "Batch ReadBuffer + ReleaseBuffer", "NOT STARTED",
        "15.1% CPU (buffer read) + 4.1% CPU (buffer release) = 19.2% post-prefetch",
        "Extension (pg_diskann)", "Medium",
        "ReadBuffer and UnlockReleaseBuffer are still called individually per neighbor via separate Rust→C FFI calls. "
        "Each call pays sigsetjmp + check_active_thread overhead. At ~R neighbors per hop and ~20–40 hops per query, "
        "this is thousands of individual FFI crossings.",
        "Extend the C shim to accept a batch of page IDs, perform ReadBuffer for all in a single C loop, "
        "and return an array of buffer pointers. Similarly batch ReleaseBuffer calls. Same pattern that worked for prefetch.",
        "+8–10% QPS. Same approach as Opt #1 (+16%), applied to read and release paths.")

    add_opt_item(doc, 4, "Pre-allocate Neighbor List Vec", "NOT STARTED",
        "1.2% CPU (search_neighbor_list_realloc) + page faults",
        "Extension (pg_diskann)", "Low",
        "The Vec holding neighbor IDs for the current hop is not pre-sized. It grows via realloc as neighbors "
        "are discovered, contributing to page faults and 1.2% CPU overhead.",
        "Pre-allocate Vec with capacity = max_neighbors (R=32 or R=64) at scan start. The required size "
        "is known from index metadata.",
        "+1% QPS, fewer page faults.")

    add_opt_item(doc, 5, "Fix amcostestimate for Multiple Indexes", "NOT STARTED",
        "Correctness bug",
        "Extension (pg_diskann)", "Low",
        "amcostestimate returns identical costs for all DiskANN indexes regardless of R or size. "
        "When multiple DiskANN indexes exist, the planner picks one arbitrarily. Required manual workaround "
        "(disabling indexes via pg_index.indisvalid) during benchmarking.",
        "Implement proper cost estimation based on R, l_value_search, and index size.",
        "Correct index selection. No direct QPS impact but necessary for production use.")

    add_heading(doc, "Priority 1 — Medium Impact", level=2)

    add_opt_item(doc, 6, "Pre-size HashMap + Replace SipHash with FxHash", "NOT STARTED",
        "0.9% CPU (visited set, post-prefetch; was 3.5–4.5% before)",
        "Upstream (diskann lib)", "Low-Medium",
        "Visited-set HashMap uses Rust's default SipHash (cryptographic-grade, designed for HashDoS resistance). "
        "For an internal set tracking integer node IDs, this is unnecessary overhead. HashMap is also not pre-sized, "
        "causing rehash events.",
        "Replace SipHash with FxHash (fast non-cryptographic hash). Pre-size HashMap to l_value_search capacity.",
        "+2–3% QPS from faster hash operations and eliminated rehash overhead.")

    add_opt_item(doc, 7, "Pool/Reuse SearchScratch + Tokio Runtime", "NOT STARTED",
        "Per-scan allocation overhead + 0.2% CPU (Tokio)",
        "Both (extension + upstream)", "Medium",
        "Each index scan creates a new SearchScratch (priority queue, visited set, buffers) and a new Tokio async runtime. "
        "Tokio runtime creation involves thread pool setup, destroyed after each scan even for serial queries.",
        "Pool SearchScratch per-connection using PG memory contexts or thread-local cache. "
        "Create Tokio runtime once per backend process.",
        "+1–2% QPS, reduced page faults from stable memory allocation.")

    add_opt_item(doc, 8, "C Shim for Full Buffer Loop (remaining)", "PARTIALLY DONE",
        "Residual FFI gap after Opt #1",
        "Extension (pg_diskann)", "High",
        "After batch prefetch, ReadBuffer (15.1%) and ReleaseBuffer (4.1%) still cross FFI individually. "
        "Per-buffer throughput improved but has not matched HNSW's 984 bufs/ms.",
        "Extend C shim to cover complete buffer lifecycle: prefetch → read → data access → release, "
        "all within a single C function per batch of neighbors. ~1 FFI call per hop instead of ~R.",
        "+1–2% additional QPS beyond Opt #1. Full shim brings per-buffer throughput closer to 900+ bufs/ms.")

    add_opt_item(doc, 9, "Eliminate Redundant TOAST Fetch", "NOT STARTED",
        "1.2% CPU (reorder_toast_fetch, post-prefetch)",
        "Extension (pg_diskann)", "Medium-High",
        "With NoQuantizer, pg_diskann fetches the full vector from the heap for reordering even though "
        "the exact vector was already read from the index. This triggers a TOAST decompression path.",
        "Cache vector data from the index read and skip heap fetch when NoQuantizer is active.",
        "+0.5–1% QPS.")

    add_heading(doc, "Priority 2 — Longer Term", level=2)

    add_opt_item(doc, 10, "Page Layout Co-location", "NOT STARTED",
        "Buffer count per query (2 reads/hop → 1)",
        "Extension (pg_diskann)", "High",
        "HNSW stores vectors and neighbor lists on the same page — 1 buffer read per hop. "
        "DiskANN stores them on separate pages — 2 buffer reads per hop. "
        "This contributes to the 1.0–1.4× buffer count ratio.",
        "Redesign page layout to co-locate neighbor lists with corresponding vectors, similar to HNSW.",
        "+15–25% QPS (halves buffer reads per hop, cutting buffer manager CPU by ~30%).")

    add_opt_item(doc, 11, "Quantization (SQ/PQ)", "NOT STARTED",
        "Buffer count per query (2–4× reduction)",
        "Both (upstream + extension)", "High",
        "Without quantization, each vector is 768 × 4 = 3,072 bytes. With SQ8: 768 bytes. With PQ: even smaller. "
        "Fewer bytes per vector = more vectors per page = fewer buffer reads.",
        "Implement SQ8 or PQ in diskann library and pg_diskann. Use quantized vectors for search, "
        "optional full-precision reranking.",
        "+30–60% QPS. Combined with AVX-512 distance (18.6% vs pgvector 24%) and zero TOAST (0% vs 11.1%), "
        "DiskANN would have lower per-query CPU than HNSW.")

    add_opt_item(doc, 12, "Async/Deferred Telemetry", "NOT STARTED",
        "0.2% CPU (teardown_telemetry)",
        "Extension (pg_diskann)", "Low",
        "Per-query telemetry emitted synchronously via ereport in the query hot path.",
        "Buffer telemetry events and flush asynchronously at scan end or on a background timer.",
        "Minimal CPU (0.2%), but may improve P99 tail latency.")

    doc.add_page_break()

    # 5. PROJECTED OUTCOME
    add_heading(doc, "5. Projected Outcome", level=1)
    add_table(doc,
        ["Stage", "DA-R32 QPS (est.)", "vs HNSW 263 QPS", "Key Changes"],
        [
            ["Baseline (before)", "193", "1.36× slower", "—"],
            ["After Opt #1 (batch prefetch)", "223", "1.18× slower", "Prefetch eliminated"],
            ["After all P0", "~250", "~1.05×", "+Pre-alloc, +buffer batch, +amcost fix"],
            ["After P0+P1", "~260–270", "~1.0× (parity)", "+FxHash, +C shim full, +Tokio pool"],
            ["After P2 (page layout)", "~310–340", "1.2–1.3× faster", "Co-located pages"],
            ["After P2 (quantization)", "~400–500", "1.5–1.9× faster", "2–4× fewer buffers"],
        ])
    add_para(doc, "", size=4, space_after=2)
    add_para(doc, (
        "DiskANN has two inherent advantages currently masked by integration overhead: "
        "AVX-512 distance computation (18.6% CPU vs pgvector's 24%) and zero TOAST decompression "
        "(0% vs pgvector's 11.1%). Once the buffer access overhead is resolved via P0+P1, these "
        "advantages surface. P2 optimizations (page layout + quantization) would allow DiskANN to surpass HNSW."
    ), size=9)

    doc.save(OUT_PATH)
    print(f"Generated: {OUT_PATH}")
    print(f"Size: {os.path.getsize(OUT_PATH):,} bytes")


if __name__ == "__main__":
    build()
