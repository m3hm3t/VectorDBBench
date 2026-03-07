#!/usr/bin/env python3
"""Generate a Word document from Round 5 benchmark results."""

import json
from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

REPORT_DIR = Path(__file__).parent
IMAGES_DIR = REPORT_DIR  # images are at top level
PLOTS_DIR = REPORT_DIR / "plots"  # duplicates in plots/
RESULTS_JSON = REPORT_DIR / "benchmark_results.json"
OUTPUT_DOCX = REPORT_DIR / "Benchmark_Report_Round5.docx"


def set_cell_shading(cell, color_hex):
    shading_elm = cell._element.get_or_add_tcPr()
    shading = shading_elm.makeelement(
        qn("w:shd"),
        {qn("w:val"): "clear", qn("w:color"): "auto", qn("w:fill"): color_hex},
    )
    shading_elm.append(shading)


def style_header_row(row, bg="1F4E79"):
    for cell in row.cells:
        set_cell_shading(cell, bg)
        for p in cell.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in p.runs:
                run.font.bold = True
                run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                run.font.size = Pt(9)


def add_table_from_rows(doc, headers, data_rows, bold_cols=None):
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
    for ri, row_data in enumerate(data_rows):
        row = table.add_row()
        for i, val in enumerate(row_data):
            cell = row.cells[i]
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(str(val))
            run.font.size = Pt(9)
            if bold_cols and i in bold_cols:
                run.font.bold = True
        if ri % 2 == 1:
            for cell in row.cells:
                set_cell_shading(cell, "D6E4F0")
    doc.add_paragraph()
    return table


def main():
    with open(RESULTS_JSON) as f:
        data = json.load(f)
    cfg = data["config"]
    indexes = data["indexes"]

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

    # ===== TITLE =====
    title = doc.add_heading("Benchmark Report — Round 5", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = sub.add_run("Cohere-Large-10M  |  Standard_D32s_v6  |  Serial Only")
    run.font.size = Pt(14)
    run.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
    doc.add_paragraph()

    # ===== CONFIG SUMMARY IMAGE + TEXT =====
    doc.add_heading("Configuration Summary", level=1)
    p = doc.add_paragraph()
    p.add_run(
        "The chart below summarises the full benchmark configuration at a glance — "
        "dataset properties, VM specification, PostgreSQL tuning parameters, and "
        "index build settings for all three index variants tested in this round. "
        "Round 5 scales the workload from 1 M to 10 M vectors (Cohere-Large-10M) "
        "while keeping the same D32s_v6 VM and tuned PG configuration from Round 3."
    )
    config_img = IMAGES_DIR / "00_config_summary.png"
    if config_img.exists():
        doc.add_picture(str(config_img), width=Inches(6.2))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph()

    # ===== DATASET =====
    doc.add_heading("Dataset", level=1)
    add_table_from_rows(doc,
        ["Property", "Value"],
        [
            ["Name", cfg["dataset"]],
            ["Vectors", f'{cfg["num_vectors"]:,}'],
            ["Dimensions", str(cfg["dim"])],
            ["Queries", f'{cfg["num_queries"]:,}'],
            ["Distance", cfg["distance_metric"]],
            ["K", str(cfg["k"])],
            ["Runs/point", str(cfg["num_runs"])],
            ["Warmup", f'{cfg["warmup_queries"]:,}'],
        ],
    )

    # ===== VM =====
    doc.add_heading("VM Configuration", level=1)
    add_table_from_rows(doc,
        ["Property", "Value"],
        [
            ["SKU", "Standard_D32s_v6"],
            ["vCPU", "32"],
            ["RAM", "128 GB"],
            ["Disk", "2 TB NVMe"],
            ["PostgreSQL", "17.7 (pgenv)"],
            ["pgvector", "0.8.1"],
            ["pg_diskann", "0.6.3"],
        ],
    )

    # ===== PG TUNING =====
    doc.add_heading("PostgreSQL Tuning (Same as Round 3)", level=1)
    tune_rows = [[k, str(v)] for k, v in cfg["pg_tune"].items()]
    add_table_from_rows(doc, ["Parameter", "Value"], tune_rows)

    # ===== INDEX CONFIGURATIONS =====
    doc.add_heading("Index Configurations", level=1)
    idx_rows = []
    for name, idx in indexes.items():
        bp = idx["build_params"]
        params_str = ", ".join(f"{k}={v}" for k, v in bp.items())
        size_gb = f'{idx["index_size_mb"] / 1024:.1f} GB'
        build_s = idx["build_time_s"]
        build_str = f"{build_s:.0f}s ({build_s / 60:.0f} min)"
        idx_rows.append([name, idx["index_type"], params_str, size_gb, build_str])
    add_table_from_rows(doc,
        ["Name", "Type", "Build Params", "Size", "Build Time"],
        idx_rows,
    )

    # ===== SERIAL SEARCH RESULTS =====
    doc.add_heading("Serial Results (10M vectors, single-threaded)", level=1)
    headers = ["Algorithm", "Search Param", "QPS", "Recall@10", "P50 ms", "P95 ms", "P99 ms", "P99.9 ms"]
    sr_rows = []
    for name, idx in indexes.items():
        for sr in idx["search_results"]:
            m = sr["median"]
            sr_rows.append([
                name,
                str(sr["search_param_value"]),
                str(int(m["qps"])),
                f'{m["recall"]:.4f}',
                f'{m["p50_ms"]:.2f}',
                f'{m["p95_ms"]:.2f}',
                f'{m["p99_ms"]:.2f}',
                f'{m["p999_ms"]:.2f}',
            ])
    add_table_from_rows(doc, headers, sr_rows)

    # ===== RECALL-MATCHED QPS COMPARISON =====
    doc.add_heading("Recall-Matched QPS Comparison (HNSW vs DiskANN)", level=1)
    p = doc.add_paragraph()
    p.add_run("Comparing at similar recall levels (HNSW advantage shown):").italic = True
    doc.add_paragraph()

    recall_match = [
        ("~0.86", "ef=10 (0.8621)", "L=10 (0.8384)", "—", "944", "721", "—", "+31%", "—"),
        ("~0.93", "ef=20 (0.9316)", "L=30 (0.9199)", "L=10 (0.9271)", "679", "516", "487", "+32%", "+39%"),
        ("~0.96", "ef=40 (0.9636)", "L=75 (0.9625)", "L=30 (0.9657)", "460", "306", "318", "+50%", "+45%"),
        ("~0.98", "ef=64 (0.9803)", "L=150 (0.9811)", "L=50 (0.9806)", "331", "177", "234", "+87%", "+41%"),
        ("~0.987", "ef=100 (0.9873)", "L=200 (0.9837)", "L=75 (0.9868)", "230", "137", "173", "+68%", "+33%"),
        ("~0.989", "ef=128 (0.9890)", "L=400 (0.9893)", "L=100 (0.9892)", "186", "64", "135", "+191%", "+38%"),
        ("~0.993", "ef=200 (0.9930)", "—", "L=150 (0.9932)", "126", "—", "89", "—", "+42%"),
        ("~0.995", "ef=256 (0.9943)", "—", "L=200 (0.9946)", "100", "—", "64", "—", "+56%"),
        ("~0.997", "ef=400 (0.9966)", "—", "L=300 (0.9959)", "66", "—", "40", "—", "+65%"),
        ("~0.997", "ef=512 (0.9976)", "—", "L=400 (0.9967)", "50", "—", "24", "—", "+108%"),
    ]
    add_table_from_rows(doc,
        ["Recall Target", "HNSW (ef)", "DA-r32 (L)", "DA-r64 (L)",
         "HNSW QPS", "DA-r32 QPS", "DA-r64 QPS", "HNSW vs r32", "HNSW vs r64"],
        recall_match,
        bold_cols={7, 8},
    )
    p = doc.add_paragraph()
    run = p.add_run("HNSW wins at every recall level, with advantages ranging from +31% to +191%.")
    run.font.bold = True

    # ===== ROUND 3 → ROUND 5 SCALING =====
    doc.add_heading("Round 3 (1M) → Round 5 (10M) Scaling Comparison", level=1)
    scaling_data = [
        ("hnsw_m32", "ef=10", "1048", "944", "−10%", "0.8945", "0.8621", "−0.032"),
        ("hnsw_m32", "ef=100", "250", "230", "−8%", "0.9918", "0.9873", "−0.005"),
        ("hnsw_m32", "ef=256", "110", "100", "−9%", "0.9980", "0.9943", "−0.004"),
        ("hnsw_m32", "ef=512", "60", "50", "−17%", "0.9991", "0.9976", "−0.002"),
        ("diskann_r32", "L=10", "851", "721", "−15%", "0.8945", "0.8384", "−0.056"),
        ("diskann_r32", "L=100", "266", "247", "−7%", "0.9824", "0.9698", "−0.013"),
        ("diskann_r32", "L=200", "148", "137", "−7%", "0.9912", "0.9837", "−0.008"),
        ("diskann_r32", "L=400", "70", "64", "−9%", "0.9950", "0.9893", "−0.006"),
        ("diskann_r64", "L=10", "563", "487", "−13%", "0.9436", "0.9271", "−0.017"),
        ("diskann_r64", "L=100", "152", "135", "−11%", "0.9931", "0.9892", "−0.004"),
        ("diskann_r64", "L=200", "74", "64", "−14%", "0.9971", "0.9946", "−0.003"),
        ("diskann_r64", "L=400", "33", "24", "−27%", "0.9988", "0.9967", "−0.002"),
    ]
    add_table_from_rows(doc,
        ["Algorithm", "Param", "R3 QPS (1M)", "R5 QPS (10M)", "QPS Drop",
         "R3 Recall", "R5 Recall", "Recall Drop"],
        scaling_data,
        bold_cols={4},
    )

    # Scaling observations
    doc.add_heading("Scaling Observations", level=2)
    observations = [
        "HNSW scales better from 1M→10M: QPS drops only 8–17% while DiskANN drops 7–27%.",
        "Recall degradation is modest across all algorithms at 10M — the indexes handle the 10× scale increase well.",
        "DiskANN-r64 suffers most at high search effort (L=400): 27% QPS drop and P99 climbs to 68.6 ms.",
    ]
    for obs in observations:
        p = doc.add_paragraph(style="List Bullet")
        p.add_run(obs)

    # ===== BUILD TIME & SIZE COMPARISON =====
    doc.add_heading("Build Time & Size Comparison (1M → 10M)", level=1)
    build_data = [
        ("hnsw_m32", "268s", "4992s", "18.6×", "3.8 GB", "38.1 GB", "10.0×"),
        ("diskann_r32", "291s", "4051s", "13.9×", "4.0 GB", "39.8 GB", "10.0×"),
        ("diskann_r64", "457s", "6638s", "14.5×", "4.2 GB", "41.4 GB", "9.9×"),
    ]
    add_table_from_rows(doc,
        ["Index", "R3 Time (1M)", "R5 Time (10M)", "Growth",
         "R3 Size", "R5 Size", "Growth"],
        build_data,
        bold_cols={3, 6},
    )
    build_obs = [
        "Index sizes scale linearly (~10×) as expected for a 10× data increase.",
        "DiskANN-r32 builds fastest at 10M (68 min) — 19% faster than HNSW (83 min). At 1M it was 9% slower.",
        "HNSW build cost grows super-linearly (18.6×) at 10M compared to DiskANN (13.9–14.5×).",
        "DiskANN has a build-time advantage at larger scale, even though HNSW was faster at 1M.",
    ]
    for obs in build_obs:
        p = doc.add_paragraph(style="List Bullet")
        p.add_run(obs)
    doc.add_paragraph()

    # ===== KEY FINDINGS =====
    doc.add_heading("Key Findings", level=1)
    findings = [
        ("HNSW still wins at 10M on this VM",
         "At every recall level, HNSW delivers 31–191% higher QPS than DiskANN."),
        ("128 GB RAM is still sufficient",
         "At 10M, indexes are 38–41 GB and the base table is ~29 GB. Total data (~70 GB) "
         "fits within shared_buffers (32 GB) + OS page cache (96 GB), so even at 10M, data "
         "is largely memory-resident."),
        ("DiskANN builds faster at scale",
         "DiskANN-r32 built in 68 min vs HNSW's 83 min (18% faster). HNSW's build cost "
         "grows super-linearly while DiskANN grows sub-linearly per vector."),
        ("HNSW's advantage narrowed at low-recall operating point",
         "At ~0.86 recall, HNSW is +31% faster (vs +23% at 1M for a similar recall band). "
         "But at mid- to high-recall, the gap has actually widened."),
        ("DiskANN-r64 shows the worst scaling",
         "At L=400, QPS dropped 27% (33→24) and P99 jumped to 68.6 ms. The wider graph "
         "(64 neighbors) does more random I/O per hop."),
        ("To observe DiskANN's disk-based advantage",
         "A test with either a much larger dataset (50M+ vectors) that exceeds RAM, or a "
         "memory-constrained VM (e.g., 32 GB RAM) where indexes spill to NVMe would be needed."),
    ]
    for i, (title_text, desc) in enumerate(findings, 1):
        p = doc.add_paragraph()
        run_num = p.add_run(f"{i}. ")
        run_num.font.bold = True
        run_title = p.add_run(title_text)
        run_title.font.bold = True
        p.add_run(f" — {desc}")

    # ===== CHARTS =====
    chart_names = {
        "01_recall_vs_qps.png": "Recall vs QPS (Pareto Frontier)",
        "02_build_time_and_size.png": "Index Build Time & Disk Footprint",
        "03_recall_qps_bubble.png": "Recall–QPS Bubble Chart (bubble = build time)",
        "04_recall_vs_p50.png": "Recall vs P50 (Median) Latency",
        "05_recall_vs_p95.png": "Recall vs P95 Latency",
        "06_recall_vs_p99.png": "Recall vs P99 Latency",
        "07_recall_vs_p999.png": "Recall vs P99.9 Latency",
        "08_combined_latency.png": "Combined Latency Overview",
        "10_concurrent_scaling.png": "Concurrent Scaling (serial only — placeholder)",
    }

    # collect images from both dirs, deduplicate by name
    image_files = {}
    for d in [IMAGES_DIR, PLOTS_DIR]:
        for img in sorted(d.glob("*.png")):
            if img.name != "00_config_summary.png":  # already included above
                image_files[img.name] = img
    image_files = dict(sorted(image_files.items()))

    if image_files:
        doc.add_page_break()
        doc.add_heading("Charts", level=1)
        for fname, img_path in image_files.items():
            chart_title = chart_names.get(fname, fname.replace("_", " ").replace(".png", "").title())
            doc.add_heading(chart_title, level=2)
            doc.add_picture(str(img_path), width=Inches(6.0))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            doc.add_paragraph()

    # Save
    doc.save(str(OUTPUT_DOCX))
    print(f"Word document saved to: {OUTPUT_DOCX}")


if __name__ == "__main__":
    main()
