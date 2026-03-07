#!/usr/bin/env python3
"""Generate a Word document from Round 3 benchmark results."""

import json
import os
from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

REPORT_DIR = Path(__file__).parent
IMAGES_DIR = REPORT_DIR / "report_round3"
RESULTS_JSON = REPORT_DIR / "benchmark_results.json"
OUTPUT_DOCX = REPORT_DIR / "Benchmark_Report_Round3.docx"


def set_cell_shading(cell, color_hex):
    """Set background color of a table cell."""
    shading_elm = cell._element.get_or_add_tcPr()
    shading = shading_elm.makeelement(
        qn("w:shd"),
        {
            qn("w:val"): "clear",
            qn("w:color"): "auto",
            qn("w:fill"): color_hex,
        },
    )
    shading_elm.append(shading)


def style_header_row(row, bg_color="1F4E79"):
    """Style a header row with background color and white bold text."""
    for cell in row.cells:
        set_cell_shading(cell, bg_color)
        for p in cell.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in p.runs:
                run.font.bold = True
                run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                run.font.size = Pt(9)


def add_data_row(table, values, bold_cols=None, align_center=True):
    """Add a data row with optional bold columns."""
    row = table.add_row()
    for i, val in enumerate(values):
        cell = row.cells[i]
        p = cell.paragraphs[0]
        if align_center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(str(val))
        run.font.size = Pt(9)
        if bold_cols and i in bold_cols:
            run.font.bold = True
    return row


def add_kv_table(doc, rows, col_widths=None):
    """Add a two-column key-value table."""
    table = doc.add_table(rows=1, cols=len(rows[0]))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Header
    for i, hdr in enumerate(rows[0]):
        cell = table.rows[0].cells[i]
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = cell.paragraphs[0].add_run(hdr)
        run.font.bold = True
        run.font.size = Pt(9)
    style_header_row(table.rows[0])

    for row_data in rows[1:]:
        add_data_row(table, row_data)
    doc.add_paragraph()
    return table


def main():
    with open(RESULTS_JSON) as f:
        data = json.load(f)

    cfg = data["config"]
    indexes = data["indexes"]

    doc = Document()

    # -- Styles --
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

    # ===== TITLE =====
    title = doc.add_heading("Benchmark Report — Round 3", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run("D32s_v6 — Tuned PostgreSQL Configuration")
    run.font.size = Pt(14)
    run.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
    doc.add_paragraph()

    # ===== DATASET =====
    doc.add_heading("Dataset", level=1)
    add_kv_table(doc, [
        ["Property", "Value"],
        ["Name", cfg["dataset"]],
        ["Vectors", f'{cfg["num_vectors"]:,}'],
        ["Dimensions", str(cfg["dim"])],
        ["Queries", f'{cfg["num_queries"]:,}'],
        ["Distance", cfg["distance_metric"]],
        ["K", str(cfg["k"])],
        ["Runs/point", str(cfg["num_runs"])],
        ["Warmup", f'{cfg["warmup_queries"]:,}'],
    ])

    # ===== VM =====
    doc.add_heading("VM Configuration", level=1)
    add_kv_table(doc, [
        ["Property", "Value"],
        ["SKU", "Standard_D32s_v6"],
        ["vCPU", "32"],
        ["RAM", "128 GB"],
        ["Disk", "2 TB NVMe"],
        ["PostgreSQL", "17.7 (pgenv)"],
        ["pgvector", "0.8.1"],
        ["pg_diskann", "0.6.3"],
    ])

    # ===== PG TUNING =====
    doc.add_heading("PostgreSQL Tuning", level=1)
    tuning = cfg["pg_tune"]
    changes = {
        "shared_buffers": "← was 64GB (halved: 25% of RAM)",
        "effective_cache_size": "← was 192GB (was > total RAM!)",
        "work_mem": "← was 512MB",
        "wal_level": "← was replica (NEW)",
        "max_wal_senders": "← was 10 (NEW)",
        "synchronous_commit": "← was on (NEW)",
        "full_page_writes": "← was on (NEW)",
        "huge_pages": "← was \"try\" (no effect)",
    }
    tune_rows = [["Parameter", "Value", "Changed from Round 1"]]
    for param, val in tuning.items():
        change = changes.get(param, "—")
        tune_rows.append([param, str(val), change])
    add_kv_table(doc, tune_rows)

    # ===== INDEX CONFIGURATIONS =====
    doc.add_heading("Index Configurations", level=1)
    idx_rows = [["Name", "Type", "Build Params", "Size", "Build Time"]]
    for name, idx in indexes.items():
        bp = idx["build_params"]
        params_str = ", ".join(f"{k}={v}" for k, v in bp.items())
        size_gb = f'{idx["index_size_mb"] / 1024:.1f} GB'
        build_time = f'{idx["build_time_s"]:.0f}s'
        idx_rows.append([name, idx["index_type"], params_str, size_gb, build_time])
    add_kv_table(doc, idx_rows)

    # ===== SEARCH RESULTS =====
    doc.add_heading("Search Results", level=1)
    headers = ["Algorithm", "Search Param", "QPS", "Recall@10", "P50 ms", "P95 ms", "P99 ms", "P99.9 ms"]
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, hdr in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = cell.paragraphs[0].add_run(hdr)
        run.font.bold = True
        run.font.size = Pt(9)
    style_header_row(table.rows[0])

    # Alternating row colors
    row_idx = 0
    for name, idx in indexes.items():
        for sr in idx["search_results"]:
            m = sr["median"]
            values = [
                name,
                str(sr["search_param_value"]),
                str(int(m["qps"])),
                f'{m["recall"]:.4f}',
                f'{m["p50_ms"]:.2f}',
                f'{m["p95_ms"]:.2f}',
                f'{m["p99_ms"]:.2f}',
                f'{m["p999_ms"]:.2f}',
            ]
            row = add_data_row(table, values)
            if row_idx % 2 == 1:
                for cell in row.cells:
                    set_cell_shading(cell, "D6E4F0")
            row_idx += 1
    doc.add_paragraph()

    # ===== ROUND 1 → 3 IMPROVEMENT =====
    doc.add_heading("Round 1 → Round 3 QPS Improvement", level=1)
    improvement_data = [
        ("hnsw_m32", "ef=10", 852, 1048),
        ("hnsw_m32", "ef=100", 201, 250),
        ("hnsw_m32", "ef=256", 88, 110),
        ("hnsw_m32", "ef=512", 47, 60),
        ("diskann_r32", "L=10", 728, 851),
        ("diskann_r32", "L=100", 223, 266),
        ("diskann_r32", "L=200", 123, 148),
        ("diskann_r32", "L=400", 59, 70),
        ("diskann_r64", "L=10", 468, 563),
        ("diskann_r64", "L=100", 126, 152),
        ("diskann_r64", "L=400", 28, 33),
    ]
    imp_headers = ["Algorithm", "Param", "R1 QPS", "R3 QPS", "Change"]
    imp_table = doc.add_table(rows=1, cols=len(imp_headers))
    imp_table.style = "Table Grid"
    imp_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, hdr in enumerate(imp_headers):
        cell = imp_table.rows[0].cells[i]
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = cell.paragraphs[0].add_run(hdr)
        run.font.bold = True
        run.font.size = Pt(9)
    style_header_row(imp_table.rows[0])

    for ri, (algo, param, r1, r3) in enumerate(improvement_data):
        pct = f"+{(r3 - r1) / r1 * 100:.0f}%"
        row = add_data_row(imp_table, [algo, param, str(r1), str(r3), pct], bold_cols={4})
        if ri % 2 == 1:
            for cell in row.cells:
                set_cell_shading(cell, "D6E4F0")
    doc.add_paragraph()

    # ===== KEY TUNING CHANGES =====
    doc.add_heading("Key Tuning Changes That Drove Improvement", level=1)
    changes_list = [
        ("huge_pages=on", "18,000 × 2 MB pages pre-allocated via sysctl; eliminates TLB misses for 32 GB shared_buffers"),
        ("wal_level=minimal + synchronous_commit=off + full_page_writes=off", "Eliminates WAL generation overhead"),
        ("shared_buffers 64→32 GB", "Right-sized to 25% of RAM; was 50% causing memory pressure"),
        ("effective_cache_size 192→96 GB", "Was > total RAM, misleading the query planner"),
        ("work_mem 512MB→1GB", "More headroom for in-memory sort/hash operations"),
    ]
    for i, (title_text, desc) in enumerate(changes_list, 1):
        p = doc.add_paragraph()
        run_num = p.add_run(f"{i}. ")
        run_num.font.bold = True
        run_title = p.add_run(title_text)
        run_title.font.bold = True
        p.add_run(f" — {desc}")

    # ===== CHARTS =====
    image_files = sorted(IMAGES_DIR.glob("*.png"))
    if image_files:
        doc.add_page_break()
        doc.add_heading("Charts", level=1)
        # Friendly names for chart images
        chart_names = {
            "00_config_summary.png": "Configuration Summary",
            "01_recall_vs_qps.png": "Recall vs QPS",
            "02_build_time_and_size.png": "Build Time & Index Size",
            "03_recall_qps_bubble.png": "Recall–QPS Bubble Chart",
            "04_recall_vs_p50.png": "Recall vs P50 Latency",
            "05_recall_vs_p95.png": "Recall vs P95 Latency",
            "06_recall_vs_p99.png": "Recall vs P99 Latency",
            "07_recall_vs_p999.png": "Recall vs P99.9 Latency",
            "08_combined_latency.png": "Combined Latency Overview",
        }
        for img_path in image_files:
            chart_title = chart_names.get(img_path.name, img_path.stem.replace("_", " ").title())
            doc.add_heading(chart_title, level=2)
            doc.add_picture(str(img_path), width=Inches(6.0))
            last_para = doc.paragraphs[-1]
            last_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            doc.add_paragraph()

    # Save
    doc.save(str(OUTPUT_DOCX))
    print(f"Word document saved to: {OUTPUT_DOCX}")


if __name__ == "__main__":
    main()
