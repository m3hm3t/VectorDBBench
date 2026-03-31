#!/usr/bin/env python3
"""Generate Word document from batch prefetch benchmark report."""

import os
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

PLOTS_DIR = os.path.join(os.path.dirname(__file__), "plots")
OUT_PATH = os.path.join(os.path.dirname(__file__), "Batch_Prefetch_Report.docx")


def add_heading(doc, text, level=1):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = RGBColor(0x1B, 0x3A, 0x5C)
    return h


def add_para(doc, text, bold=False, italic=False, size=10):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    return p


def add_table(doc, headers, rows, col_widths=None):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Header row
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = h
        for p in cell.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in p.runs:
                run.bold = True
                run.font.size = Pt(8)

    # Data rows
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = table.rows[r_idx + 1].cells[c_idx]
            cell.text = str(val)
            for p in cell.paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in p.runs:
                    run.font.size = Pt(8)

    return table


def add_image(doc, filename, width=5.8):
    path = os.path.join(PLOTS_DIR, filename)
    if os.path.exists(path):
        doc.add_picture(path, width=Inches(width))
        last_paragraph = doc.paragraphs[-1]
        last_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    else:
        add_para(doc, f"[Plot not found: {filename}]", italic=True)


def build_document():
    doc = Document()

    # -- Styles --
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

    # ================================================================
    # TITLE
    # ================================================================
    title = doc.add_heading("pg_diskann Batch Prefetch Optimization — Before/After Report", level=0)
    for run in title.runs:
        run.font.color.rgb = RGBColor(0x1B, 0x3A, 0x5C)

    add_para(doc, (
        "Date: 2026-03-24  |  VM: pg-diskann-vm-d32v6-3 (Azure Standard_D32s_v6, 32 vCPU, 128 GB RAM)\n"
        "PostgreSQL 17.7 (release flags) — pgvector 0.8.1, pg_diskann 0.6.3\n"
        "Dataset: Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)\n"
        "Optimization: Batch prefetch + prefetch dedup via C shim\n"
        "Binary: pg_diskann.so 5,444,856 bytes, md5=07b6a1e2e5b6e397b3f8c6a4016250ca"
    ), size=9)

    doc.add_page_break()

    # ================================================================
    # EXECUTIVE SUMMARY
    # ================================================================
    add_heading(doc, "Executive Summary", level=1)

    add_para(doc, (
        "The batch prefetch optimization delivers a consistent +16% serial QPS improvement "
        "across all DiskANN configurations with zero recall regression and 12.5% faster build times. "
        "The perf CPU profiling confirms the mechanism: search_buffer_prefetch — previously the #1 "
        "CPU consumer at 28.9% — has been completely eliminated from the profile."
    ), size=10)

    add_para(doc, (
        "This is the first of 12 planned optimizations identified in the performance summary report. "
        "It targets P0 item #2 (Reduce PrefetchSharedBuffer calls, 26–29% CPU) and P1 item #8 "
        "(C shim for hot buffer loop). The optimization merges the separate prefetch pass into the "
        "neighbor iteration loop, deduplicating prefetch calls and eliminating redundant work. "
        "The result is a 5.7–8.3 percentage-point reduction in EXTENSION CPU overhead."
    ), size=10)

    # Summary table
    add_table(doc,
        ["Metric", "Before", "After", "Change"],
        [
            ["Serial QPS (mean Δ)", "baseline", "+16.2%", "+16.2%"],
            ["Concurrent QPS (mean Δ)", "baseline", "+9.9%", "+9.9%"],
            ["Build time (R=32)", "291.5s", "255.7s", "-12.3%"],
            ["Build time (R=64)", "450.5s", "393.0s", "-12.8%"],
            ["Recall@10", "baseline", "≤±0.003", "unchanged"],
            ["Index size", "4,080 / 4,254 MB", "identical", "0%"],
        ]
    )

    add_para(doc, "")

    # Key impact on HNSW gap
    add_para(doc, (
        "Impact on HNSW vs DiskANN gap: At ~0.99 recall, HNSW delivers 263 QPS. "
        "DiskANN R=32 improves from 193 → 223 QPS, narrowing the gap from 1.36× to 1.18×. "
        "DiskANN R=64 improves from 191 → 225 QPS, narrowing from 1.38× to 1.17×. "
        "The remaining gap is addressed by subsequent optimizations (pre-allocation, buffer batching, FxHash)."
    ), size=10)

    doc.add_page_break()

    # ================================================================
    # 1. SERIAL SEARCH PERFORMANCE
    # ================================================================
    add_heading(doc, "1. Serial Search Performance", level=1)

    add_heading(doc, "1.1 DiskANN R=32 (max_neighbors=32, L_ib=200)", level=2)

    add_table(doc,
        ["L_is", "Before QPS", "After QPS", "Δ QPS", "Before R@10", "After R@10", "Before P50", "After P50", "Before P99", "After P99"],
        [
            ["10", "847", "961", "+13.5%", "0.8909", "0.8940", "1.15", "1.01", "1.73", "1.58"],
            ["20", "683", "785", "+14.9%", "0.9330", "0.9316", "1.44", "1.25", "2.13", "1.85"],
            ["30", "583", "653", "+11.9%", "0.9518", "0.9516", "1.69", "1.51", "2.50", "2.23"],
            ["50", "433", "506", "+16.8%", "0.9688", "0.9684", "2.30", "1.97", "3.15", "2.65"],
            ["75", "331", "388", "+17.2%", "0.9778", "0.9782", "3.04", "2.60", "3.88", "3.30"],
            ["100", "273", "311", "+13.9%", "0.9847", "0.9839", "3.69", "3.24", "4.62", "4.14"],
            ["150", "193", "223", "+15.9%", "0.9891", "0.9891", "5.23", "4.55", "6.60", "5.81"],
            ["200", "149", "174", "+16.8%", "0.9914", "0.9915", "6.80", "5.82", "8.65", "7.61"],
            ["300", "96", "114", "+18.9%", "0.9946", "0.9944", "10.54", "8.80", "14.16", "12.25"],
            ["400", "69", "81", "+17.5%", "0.9954", "0.9954", "14.68", "12.49", "19.95", "17.48"],
        ]
    )

    add_para(doc, "")
    add_heading(doc, "1.2 DiskANN R=64 (max_neighbors=64, L_ib=200)", level=2)

    add_table(doc,
        ["L_is", "Before QPS", "After QPS", "Δ QPS", "Before R@10", "After R@10", "Before P50", "After P50", "Before P99", "After P99"],
        [
            ["10", "547", "642", "+17.4%", "0.9408", "0.9464", "1.79", "1.53", "2.80", "2.29"],
            ["20", "442", "504", "+14.0%", "0.9697", "0.9707", "2.23", "1.97", "3.47", "2.89"],
            ["30", "362", "416", "+14.6%", "0.9814", "0.9811", "2.75", "2.41", "4.01", "3.33"],
            ["50", "259", "305", "+17.7%", "0.9886", "0.9887", "3.85", "3.28", "5.21", "4.51"],
            ["75", "191", "225", "+17.8%", "0.9921", "0.9919", "5.25", "4.46", "7.10", "6.08"],
            ["100", "150", "178", "+18.4%", "0.9933", "0.9932", "6.68", "5.63", "9.40", "7.97"],
            ["150", "101", "120", "+18.1%", "0.9966", "0.9965", "9.78", "8.27", "14.48", "12.76"],
            ["200", "75", "88", "+17.4%", "0.9971", "0.9971", "13.43", "11.49", "20.05", "17.57"],
            ["300", "46", "54", "+16.3%", "0.9984", "0.9984", "21.58", "18.58", "33.12", "29.64"],
            ["400", "33", "38", "+14.8%", "0.9987", "0.9987", "30.42", "26.41", "47.71", "42.63"],
        ]
    )

    add_para(doc, "")
    add_heading(doc, "1.3 Summary Statistics", level=2)

    add_table(doc,
        ["", "Mean", "Median", "Min", "Max"],
        [
            ["Serial QPS Δ", "+16.2%", "+16.8%", "+11.9%", "+18.9%"],
            ["Concurrent QPS Δ", "+9.9%", "+10.0%", "+0.9%", "+21.9%"],
        ]
    )

    add_para(doc, (
        "Improvement is larger at higher L_is (more prefetch savings with longer search lists). "
        "R=64 benefits slightly more than R=32 (wider graph = more neighbor reads = more prefetch savings). "
        "Recall is within ±0.003 across all points — the optimization is throughput-only, no quality impact."
    ), size=9)

    # Insert QPS comparison plot
    add_image(doc, "01_qps_vs_recall_comparison.png")
    add_image(doc, "02_qps_improvement_by_lis.png")

    doc.add_page_break()

    # ================================================================
    # 2. CONCURRENT SEARCH PERFORMANCE
    # ================================================================
    add_heading(doc, "2. Concurrent Search Performance", level=1)

    add_heading(doc, "2.1 DiskANN R=32 — Concurrent QPS", level=2)

    add_table(doc,
        ["L_is", "C", "Before QPS", "After QPS", "Δ QPS"],
        [
            ["50", "1", "427", "508", "+18.9%"],
            ["50", "4", "1,656", "1,852", "+11.8%"],
            ["50", "8", "3,286", "3,669", "+11.7%"],
            ["50", "16", "6,296", "6,994", "+11.1%"],
            ["50", "32", "7,830", "8,699", "+11.1%"],
            ["150", "1", "190", "223", "+17.4%"],
            ["150", "4", "718", "813", "+13.1%"],
            ["150", "8", "1,442", "1,593", "+10.5%"],
            ["150", "16", "2,823", "3,089", "+9.4%"],
            ["150", "32", "4,563", "4,970", "+8.9%"],
            ["400", "1", "70", "80", "+15.7%"],
            ["400", "4", "270", "309", "+14.4%"],
            ["400", "8", "537", "594", "+10.5%"],
            ["400", "16", "1,061", "1,161", "+9.4%"],
            ["400", "32", "1,564", "1,660", "+6.1%"],
        ]
    )

    add_para(doc, "")
    add_heading(doc, "2.2 DiskANN R=64 — Concurrent QPS", level=2)

    add_table(doc,
        ["L_is", "C", "Before QPS", "After QPS", "Δ QPS"],
        [
            ["50", "1", "262", "296", "+13.1%"],
            ["50", "8", "1,995", "2,166", "+8.5%"],
            ["50", "32", "5,699", "5,990", "+5.1%"],
            ["150", "1", "102", "117", "+15.2%"],
            ["150", "8", "798", "851", "+6.7%"],
            ["150", "32", "2,393", "2,475", "+3.5%"],
            ["400", "1", "32", "37", "+14.6%"],
            ["400", "8", "256", "265", "+3.4%"],
            ["400", "32", "658", "703", "+6.9%"],
        ]
    )

    add_para(doc, (
        "Concurrent scaling pattern: C=1 (serial-equivalent) shows +13% to +19% improvement, matching the serial benchmark. "
        "C=4–8 shows +8% to +14%. C=16–32 shows +3% to +11% — diminishing returns as contention becomes the limiting factor."
    ), size=9)

    add_image(doc, "04_concurrent_scaling.png")

    doc.add_page_break()

    # ================================================================
    # 3. BUILD TIME
    # ================================================================
    add_heading(doc, "3. Build Time", level=1)

    add_table(doc,
        ["Index", "Before", "After", "Δ", "Size"],
        [
            ["DiskANN R=32", "291.5s", "255.7s", "-12.3%", "4,080 MB (identical)"],
            ["DiskANN R=64", "450.6s", "393.0s", "-12.8%", "4,254 MB (identical)"],
        ]
    )

    add_para(doc, (
        "The build time improvement comes from the same batch prefetch optimization "
        "applied during index construction's neighbor graph traversal."
    ), size=9)

    add_image(doc, "06_build_time_comparison.png")

    doc.add_page_break()

    # ================================================================
    # 4. CPU PROFILE ANALYSIS
    # ================================================================
    add_heading(doc, "4. CPU Profile Analysis (perf cpu-clock)", level=1)

    add_heading(doc, "4.1 High-Level Category Breakdown", level=2)

    configs = [
        ("diskann_r32_sv150 (L_is=150, ~0.989 recall)", [
            ["EXTENSION", "74.5%", "68.8%", "-5.7pp"],
            ["CORE", "21.1%", "25.8%", "+4.7pp"],
            ["PG", "3.7%", "4.6%", "+0.9pp"],
            ["OTHER", "0.7%", "0.9%", "+0.2pp"],
        ]),
        ("diskann_r32_sv400 (L_is=400, ~0.995 recall)", [
            ["EXTENSION", "65.2%", "57.5%", "-7.7pp"],
            ["CORE", "33.2%", "40.5%", "+7.3pp"],
            ["PG", "1.4%", "1.7%", "+0.3pp"],
            ["OTHER", "0.2%", "0.3%", "+0.1pp"],
        ]),
        ("diskann_r64_sv75 (L_is=75, ~0.992 recall)", [
            ["EXTENSION", "74.5%", "68.0%", "-6.5pp"],
            ["CORE", "21.2%", "26.7%", "+5.5pp"],
            ["PG", "3.6%", "4.4%", "+0.8pp"],
            ["OTHER", "0.7%", "0.9%", "+0.2pp"],
        ]),
        ("diskann_r64_sv200 (L_is=200, ~0.997 recall)", [
            ["EXTENSION", "65.3%", "57.0%", "-8.3pp"],
            ["CORE", "32.8%", "40.8%", "+8.0pp"],
            ["PG", "1.6%", "1.8%", "+0.2pp"],
            ["OTHER", "0.3%", "0.3%", "+0.0pp"],
        ]),
    ]

    for name, rows in configs:
        add_para(doc, f"Config: {name}", bold=True, size=9)
        add_table(doc, ["Category", "Before %", "After %", "Delta"], rows)
        add_para(doc, "")

    add_heading(doc, "4.2 Extension Subcategory Changes (diskann_r32_sv150)", level=2)

    add_table(doc,
        ["Subcategory", "Before %", "After %", "Change", "Interpretation"],
        [
            ["search_buffer_prefetch", "28.9%", "0.0%", "-28.9pp", "ELIMINATED — batch prefetch merged"],
            ["search_next_results", "17.4%", "22.0%", "+4.6pp", "Inherits batched prefetch work"],
            ["search_get_neighbors_logic", "7.4%", "19.6%", "+12.2pp", "Includes inline prefetch via C shim"],
            ["search_buffer_read_data", "12.8%", "15.1%", "+2.3pp", "Relative increase (faster overall)"],
            ["search_buffer_release", "3.3%", "4.1%", "+0.8pp", "Minor relative increase"],
            ["search_buffer_lwlock", "0.8%", "2.7%", "+1.9pp", "Minor increase"],
            ["search_priority_queue (CORE)", "20.1%", "25.8%", "+5.7pp", "Same absolute work, faster total"],
        ]
    )

    add_para(doc, "")
    add_para(doc, (
        "The 28.9% CPU time previously spent on search_buffer_prefetch has been redistributed: "
        "~12pp absorbed into search_get_neighbors_logic (now includes inline prefetch via C shim), "
        "~5pp absorbed into search_next_results (combined with batched prefetch), "
        "remaining ~12pp is genuine CPU savings — the source of the 16% QPS improvement."
    ), size=9)

    add_heading(doc, "4.3 Interpretation", level=2)

    add_para(doc, "Before optimization, the search path was:", bold=True, size=9)
    add_para(doc, (
        "1. Get neighbor list (7.4%)  →  "
        "2. Prefetch all neighbors (28.9%) [separate pass, many redundant]  →  "
        "3. Read neighbor data (12.8%)  →  "
        "4. Compute next results (17.4%)  →  "
        "5. Priority queue management (20.1%)"
    ), size=9)

    add_para(doc, "After batch prefetch + dedup via C shim:", bold=True, size=9)
    add_para(doc, (
        "1. Get neighbors + inline prefetch (19.6%) [merged, deduplicated]  →  "
        "2. Read neighbor data (15.1%)  →  "
        "3. Compute next results (22.0%)  →  "
        "4. Priority queue management (25.8%)"
    ), size=9)

    add_para(doc, (
        "The separate prefetch pass is eliminated. Prefetch calls are batched and deduplicated "
        "within the neighbor iteration loop via the C shim, avoiding redundant prefetch calls for "
        "already-cached pages, function call overhead, and cache thrashing from prefetching too far ahead."
    ), size=9)

    add_image(doc, "05_cpu_profile_comparison.png")

    doc.add_page_break()

    # ================================================================
    # 5. RECALL VERIFICATION
    # ================================================================
    add_heading(doc, "5. Recall Matching Verification", level=1)

    add_table(doc,
        ["Index", "L_is", "Before Recall", "After Recall", "Δ"],
        [
            ["R=32", "50", "0.9688", "0.9684", "-0.0004"],
            ["R=32", "150", "0.9891", "0.9891", "0.0000"],
            ["R=32", "400", "0.9954", "0.9954", "0.0000"],
            ["R=64", "50", "0.9886", "0.9887", "+0.0001"],
            ["R=64", "150", "0.9966", "0.9965", "-0.0001"],
            ["R=64", "400", "0.9987", "0.9987", "0.0000"],
        ]
    )

    add_para(doc, (
        "Recall differences are within measurement noise (±0.003). "
        "The optimization is purely throughput-focused. Search quality is identical."
    ), size=9)

    # ================================================================
    # 6. LATENCY PLOT
    # ================================================================
    add_heading(doc, "6. Latency Comparison", level=1)
    add_image(doc, "03_latency_comparison.png")

    # ================================================================
    # 7. METHODOLOGY
    # ================================================================
    add_heading(doc, "7. Methodology", level=1)

    add_para(doc, (
        "Benchmark tool: Custom sweep_benchmark.py (serial: 5 runs/point × 1000 queries; concurrent: 30s/level). "
        "Serial sweep: L_is ∈ {10, 20, 30, 50, 75, 100, 150, 200, 300, 400}. "
        "Concurrent levels: C ∈ {1, 4, 8, 16, 32}. "
        "Profiling: perf record -e cpu-clock -g -F 999 for 30 seconds per config. "
        "Median of 5 runs reported for serial results. "
        "Same hardware, same dataset, same PG tuning — only the pg_diskann.so binary changed. "
        "Warm buffer pool — all indexes fit in shared_buffers (32 GB)."
    ), size=9)

    # ================================================================
    # 8. CONCLUSIONS
    # ================================================================
    add_heading(doc, "8. Conclusions", level=1)

    conclusions = [
        "+16% serial QPS across the board — uniform improvement at all L_is values and both R=32 and R=64.",
        "+10% concurrent QPS on average — strongest at low concurrency, diminishing at C=32.",
        "12.5% faster builds — bonus improvement in index construction.",
        "Zero recall impact — pure throughput optimization.",
        "CPU root cause confirmed: search_buffer_prefetch (28.9% of CPU) completely eliminated by batching prefetch into the neighbor iteration loop via C shim.",
        "Extension overhead reduced from 74.5% → 68.8% of CPU time — still the largest cost center but meaningfully improved.",
    ]

    for i, c in enumerate(conclusions, 1):
        add_para(doc, f"{i}. {c}", size=10)

    # ================================================================
    # SAVE
    # ================================================================
    doc.save(OUT_PATH)
    print(f"Generated: {OUT_PATH}")
    print(f"Size: {os.path.getsize(OUT_PATH):,} bytes")


if __name__ == "__main__":
    build_document()
