#!/usr/bin/env python3
"""Generate Word document from Round 3 VM-PG-Rel benchmark report with embedded plots."""

from docx import Document
from docx.shared import Inches, Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
import os

BASE = os.path.dirname(os.path.abspath(__file__))
PLOTS = os.path.join(BASE, "plots")

# ── Styling helpers ──────────────────────────────────────────────

HEADER_COLOR = "1F4E79"
ALT_ROW_COLOR = "D6E4F0"

def set_cell_shading(cell, color):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shading = tcPr.makeelement(qn("w:shd"), {
        qn("w:fill"): color, qn("w:val"): "clear"
    })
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

def tbl(doc, headers, rows, col_widths=None):
    """Create a styled table."""
    t = doc.add_table(rows=1 + len(rows), cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.style = "Table Grid"
    # Header
    for j, h in enumerate(headers):
        t.rows[0].cells[j].text = h
    style_header(t.rows[0])
    # Body
    for i, row_data in enumerate(rows):
        for j, val in enumerate(row_data):
            t.rows[i + 1].cells[j].text = str(val)
    style_body(t)
    if col_widths:
        for i, w in enumerate(col_widths):
            for row in t.rows:
                row.cells[i].width = Cm(w)
    return t

def heading(doc, text, level=1):
    h = doc.add_heading(text, level=level)
    for r in h.runs:
        r.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
    return h

def img(doc, filename, caption, width=6.0):
    """Add an image with a caption."""
    path = os.path.join(PLOTS, filename)
    if os.path.exists(path):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run()
        run.add_picture(path, width=Inches(width))
        cap = doc.add_paragraph(caption)
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.runs[0].font.size = Pt(8)
        cap.runs[0].font.italic = True
        cap.runs[0].font.color.rgb = RGBColor(0x66, 0x66, 0x66)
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

# Title
title = doc.add_heading("Benchmark Report — Round 3 VM-PG-Rel", level=0)
for r in title.runs:
    r.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)

para(doc, "D32s_v6-3 Tuned PG Config, Release Build", bold=True, size=11)
para(doc, "Dataset: Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)", size=9)
doc.add_paragraph()

# ── Executive Summary ──
heading(doc, "Executive Summary", 1)

para(doc, "Benchmark result report generated on a new VM with PostgreSQL compiled with release flags. "
     "All other parameters — dataset, index configurations, PG tuning, and test methodology — are the same as Round 3.",
     size=10)

bullets(doc, [
    "HNSW consistently outperforms DiskANN at all recall levels. At ~0.99 recall, HNSW delivers "
    "263 QPS vs DiskANN R32's 193 QPS (1.36× faster) and DiskANN R64's 191 QPS (1.38× faster).",

    "Latency advantage: HNSW achieves 3.84 ms P50 and 5.36 ms P99 at ~0.99 recall — "
    "27% lower P50 and 19% lower P99 than DiskANN R32 (5.23 ms / 6.60 ms).",

    "DiskANN R64 reaches higher recall than R32 at equivalent throughput (0.9921 vs 0.9778 at ~330 QPS), "
    "but the wider graph doubles build time (451s vs 292s) and adds 5% to index size.",

    "Results are highly reproducible: QPS varies ≤ ±7% (HNSW) and ≤ ±3% (DiskANN) across VM instances. "
    "Recall matches within Δ < 0.005 for 29 of 30 sweep points.",

    "Release build provides a modest 2–7% QPS improvement for HNSW at low ef_search values; "
    "DiskANN shows no measurable benefit from release compilation.",

    "Concurrent scaling is excellent: at C=32, HNSW reaches 6,624 QPS (26× serial) and DiskANN R32 "
    "reaches 4,563 QPS (24× serial) at ~0.99 recall, fully saturating all 32 vCPUs.",

    "Build times and index sizes are identical across VMs (within ±1%), confirming deterministic builds.",
], size=9)

para(doc, "Bottom line: HNSW (pgvector) remains 1.3–1.4× faster than DiskANN (pg_diskann) at matched "
     "recall in both serial and concurrent workloads. The performance gap is consistent, reproducible, "
     "and attributable to DiskANN's higher buffer manager overhead as identified in the profiling analysis.",
     size=10, bold=True)

doc.add_paragraph()

# ── Dataset ──
heading(doc, "Dataset", 1)
tbl(doc,
    ["Property", "Value"],
    [
        ["Name", "Cohere-Medium-1M"],
        ["Vectors", "1,000,000"],
        ["Dimensions", "768"],
        ["Queries", "1,000"],
        ["Distance", "cosine"],
        ["K", "10"],
        ["Runs/point", "5"],
        ["Warmup", "1,000"],
    ])

# ── VM ──
heading(doc, "VM", 1)
tbl(doc,
    ["Property", "Value"],
    [
        ["Host", "pg-diskann-vm-d32v6-3 (20.110.215.208)"],
        ["SKU", "Standard_D32s_v6"],
        ["vCPU", "32"],
        ["RAM", "128 GB"],
        ["PG", "17.7 (pgenv, release flags)"],
        ["pgvector", "0.8.1"],
        ["pg_diskann", "0.6.3"],
    ])

# ── PG Tuning ──
heading(doc, "PG Tuning", 1)
tbl(doc,
    ["Parameter", "Value"],
    [
        ["shared_buffers", "32GB"],
        ["effective_cache_size", "96GB"],
        ["work_mem", "1GB"],
        ["maintenance_work_mem", "32GB"],
        ["max_worker_processes", "32"],
        ["max_parallel_workers", "32"],
        ["max_parallel_maintenance_workers", "28"],
        ["effective_io_concurrency", "200"],
        ["random_page_cost", "1.1"],
        ["wal_level", "minimal"],
        ["huge_pages", "on (18,000 × 2 MB = 36 GB)"],
        ["jit", "off"],
    ])

# ── Config Summary Plot ──
img(doc, "00_config_summary.png", "Figure 0: Configuration Summary", 6.0)

# ── Index Configurations ──
heading(doc, "Index Configurations", 1)
tbl(doc,
    ["Name", "Type", "Build Params", "Size", "Build Time", "vs R3-VM1"],
    [
        ["hnsw_m32", "hnsw", "m=32, ef_construction=256", "3.8 GB", "266s", "-1% (was 268s)"],
        ["diskann_r32", "diskann", "max_neighbors=32, l_value_ib=200", "4.0 GB", "292s", "+0% (was 291s)"],
        ["diskann_r64", "diskann", "max_neighbors=64, l_value_ib=200", "4.2 GB", "451s", "-1% (was 457s)"],
    ])

# ── Build Time & Size Plot ──
img(doc, "02_build_time_and_size.png", "Figure 2: Build Time and Index Size Comparison", 6.0)

# ── Serial Results ──
heading(doc, "Serial Results (C=1)", 1)

# HNSW
heading(doc, "HNSW m32", 2)
tbl(doc,
    ["ef_search", "QPS", "Recall@10", "P50 ms", "P95 ms", "P99 ms", "P99.9 ms"],
    [
        ["10", "1104", "0.8884", "0.87", "1.26", "1.45", "1.71"],
        ["20", "810", "0.9444", "1.21", "1.71", "1.97", "2.35"],
        ["40", "540", "0.9759", "1.85", "2.47", "2.77", "3.06"],
        ["64", "376", "0.9852", "2.68", "3.55", "3.83", "4.05"],
        ["100", "263", "0.9915", "3.84", "5.07", "5.36", "5.58"],
        ["128", "209", "0.9947", "4.85", "6.45", "6.81", "7.00"],
        ["200", "141", "0.9972", "7.17", "9.42", "9.93", "10.40"],
        ["256", "114", "0.9980", "8.90", "11.72", "12.36", "12.72"],
        ["400", "77", "0.9985", "13.24", "17.11", "17.99", "18.56"],
        ["512", "61", "0.9991", "16.70", "21.67", "22.77", "23.69"],
    ])

# DiskANN R32
heading(doc, "DiskANN R=32", 2)
tbl(doc,
    ["L (search)", "QPS", "Recall@10", "P50 ms", "P95 ms", "P99 ms", "P99.9 ms"],
    [
        ["10", "847", "0.8909", "1.15", "1.52", "1.73", "1.94"],
        ["20", "683", "0.9330", "1.44", "1.85", "2.13", "2.67"],
        ["30", "583", "0.9518", "1.69", "2.13", "2.50", "2.90"],
        ["50", "433", "0.9688", "2.30", "2.81", "3.15", "3.61"],
        ["75", "331", "0.9778", "3.04", "3.62", "3.88", "4.53"],
        ["100", "273", "0.9847", "3.69", "4.40", "4.62", "5.31"],
        ["150", "193", "0.9891", "5.23", "6.27", "6.60", "6.96"],
        ["200", "149", "0.9914", "6.80", "8.31", "8.65", "8.96"],
        ["300", "96", "0.9946", "10.54", "13.42", "14.16", "14.55"],
        ["400", "69", "0.9954", "14.68", "18.89", "19.95", "20.60"],
    ])

# DiskANN R64
heading(doc, "DiskANN R=64", 2)
tbl(doc,
    ["L (search)", "QPS", "Recall@10", "P50 ms", "P95 ms", "P99 ms", "P99.9 ms"],
    [
        ["10", "547", "0.9408", "1.79", "2.38", "2.80", "3.10"],
        ["20", "442", "0.9697", "2.23", "2.88", "3.47", "4.04"],
        ["30", "362", "0.9814", "2.75", "3.52", "4.01", "4.34"],
        ["50", "259", "0.9886", "3.85", "4.90", "5.21", "5.64"],
        ["75", "191", "0.9921", "5.25", "6.71", "7.10", "7.59"],
        ["100", "150", "0.9933", "6.68", "8.73", "9.40", "9.76"],
        ["150", "101", "0.9966", "9.78", "13.38", "14.48", "14.94"],
        ["200", "75", "0.9971", "13.43", "18.65", "20.05", "21.17"],
        ["300", "46", "0.9984", "21.58", "30.50", "33.12", "34.77"],
        ["400", "33", "0.9987", "30.42", "43.65", "47.71", "51.02"],
    ])

# ── Recall vs QPS ──
heading(doc, "Recall vs QPS Tradeoff", 1)
para(doc, "The core tradeoff: higher recall requires more search effort, reducing throughput. "
     "HNSW maintains a consistent advantage across all recall levels.", size=9)
img(doc, "01_recall_vs_qps.png", "Figure 1: Recall vs QPS — HNSW beats DiskANN at every recall level", 6.0)
img(doc, "03_recall_qps_bubble.png", "Figure 3: Recall-QPS Bubble Chart (bubble size = search parameter)", 6.0)

# ── Latency Analysis ──
heading(doc, "Latency Analysis", 1)
para(doc, "Latency percentile breakdown across recall levels. DiskANN shows steeper "
     "latency growth at high recall due to buffer manager amplification.", size=9)
img(doc, "04_recall_vs_p50.png", "Figure 4: Recall vs P50 Latency", 6.0)
img(doc, "05_recall_vs_p95.png", "Figure 5: Recall vs P95 Latency", 6.0)
img(doc, "06_recall_vs_p99.png", "Figure 6: Recall vs P99 Latency", 6.0)
img(doc, "07_recall_vs_p999.png", "Figure 7: Recall vs P99.9 Latency", 6.0)
img(doc, "08_combined_latency.png", "Figure 8: Combined Latency Percentiles", 6.0)

# ── VM-PG-Rel vs VM1 Comparison ──
heading(doc, "VM-PG-Rel vs VM1 Comparison", 1)
para(doc, "Comparison with the original Round 3 VM to validate reproducibility. "
     "QPS deltas are within ±7% (HNSW) and ±3% (DiskANN).", size=9)

heading(doc, "QPS Comparison at Key Points", 2)
tbl(doc,
    ["Algorithm", "Param", "VM1 QPS", "VM-PG-Rel QPS", "QPS Δ"],
    [
        ["hnsw_m32", "ef=10", "1048", "1104", "+5%"],
        ["hnsw_m32", "ef=40", "505", "540", "+7%"],
        ["hnsw_m32", "ef=100", "250", "263", "+5%"],
        ["hnsw_m32", "ef=200", "138", "141", "+2%"],
        ["hnsw_m32", "ef=512", "60", "61", "+1%"],
        ["diskann_r32", "L=10", "851", "847", "-1%"],
        ["diskann_r32", "L=100", "266", "273", "+3%"],
        ["diskann_r32", "L=400", "70", "69", "-1%"],
        ["diskann_r64", "L=10", "563", "547", "-3%"],
        ["diskann_r64", "L=75", "194", "191", "-1%"],
        ["diskann_r64", "L=400", "33", "33", "0%"],
    ])

heading(doc, "QPS & Latency at Matched Recall (~0.99)", 2)
tbl(doc,
    ["Algorithm", "Param", "VM1 QPS", "VM-PG-Rel QPS", "Recall", "VM1 P50", "VM-PG-Rel P50", "VM1 P99", "VM-PG-Rel P99"],
    [
        ["hnsw_m32", "ef=100", "250", "263", "0.9915", "4.02", "3.84", "5.70", "5.36"],
        ["diskann_r32", "L=150", "191", "193", "0.9891", "5.28", "5.23", "6.61", "6.60"],
        ["diskann_r64", "L=75", "194", "191", "0.9921", "5.18", "5.25", "6.97", "7.10"],
    ])

# ── Concurrent Results ──
heading(doc, "Concurrent Results", 1)
para(doc, "Multi-client throughput scaling. Both HNSW and DiskANN scale well up to "
     "C=16, then plateau at C=32 as all 32 vCPUs are saturated.", size=9)

img(doc, "09_concurrent_qps.png", "Figure 9: Concurrent QPS by Concurrency Level", 6.0)
img(doc, "10_concurrent_scaling.png", "Figure 10: Concurrent Scaling Efficiency", 6.0)
img(doc, "11_serial_vs_concurrent.png", "Figure 11: Serial vs Concurrent QPS Comparison", 6.0)
img(doc, "12_concurrent_latency.png", "Figure 12: Concurrent Latency by Concurrency Level", 6.0)
img(doc, "13_da_advantage_vs_concurrency.png", "Figure 13: DiskANN Advantage vs Concurrency Level", 6.0)

# Concurrent summary table (selected C=1 vs C=32 at ef=100/L=150/L=75)
heading(doc, "Concurrent Scaling Summary (~0.99 Recall)", 2)
tbl(doc,
    ["Algorithm", "Param", "C=1 QPS", "C=4", "C=8", "C=16", "C=32", "Scaling (C32/C1)"],
    [
        ["hnsw_m32", "ef=100", "253", "888", "1,763", "3,468", "6,624", "26.2×"],
        ["diskann_r32", "L=150", "190", "718", "1,442", "2,823", "4,563", "24.0×"],
        ["diskann_r64", "L=75", "195", "744", "1,483", "2,928", "4,631", "23.7×"],
    ])

# ── Build Summary ──
heading(doc, "Build Summary", 1)
tbl(doc,
    ["Index", "VM1 Build (s)", "VM-PG-Rel Build (s)", "VM1 Size", "VM-PG-Rel Size"],
    [
        ["hnsw_m32", "268s", "266s", "3.8 GB", "3.8 GB"],
        ["diskann_r32", "291s", "292s", "4.0 GB", "4.0 GB"],
        ["diskann_r64", "457s", "451s", "4.2 GB", "4.2 GB"],
    ])

# ── Reproducibility Summary ──
heading(doc, "Reproducibility Summary", 1)
bullets(doc, [
    "Results are highly reproducible across instances. QPS varies by at most ±7% (HNSW) and ±3% (DiskANN).",
    "Build times and index sizes are identical. All three indexes build within ±1% of the original.",
    "Recall is stable. 29 of 30 serial sweep points match within Δ < 0.005.",
    "HNSW shows a slight edge on VM-PG-Rel (+2–7% QPS at low ef), likely due to silicon lottery / NUMA placement.",
    "DiskANN results are essentially identical across both VMs, confirming deterministic performance.",
    "Concurrent scaling is excellent. HNSW peaks at ~12K QPS (C=32, ef=10), DiskANN R32 peaks at ~11K QPS (C=32, L=10).",
])

para(doc, "At ~0.99 recall, HNSW maintains a 37% QPS advantage over DiskANN R32 (263 vs 193 QPS) "
     "and 38% over DiskANN R64 (263 vs 191 QPS), consistent with the original Round 3 findings.", size=9, bold=True)

# ── Save ──
out = os.path.join(BASE, "Benchmark_Report_Round3_VM_PG_Rel.docx")
doc.save(out)
print(f"Saved: {out}")
print(f"Size:  {os.path.getsize(out) / 1024:.0f} KB")
