#!/usr/bin/env python3
"""Generate a Word document from Round 6 benchmark results."""

import json
from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

REPORT_DIR = Path(__file__).parent
PLOTS_DIR = REPORT_DIR / "plots"
RESULTS_JSON = REPORT_DIR / "benchmark_results.json"
OUTPUT_DOCX = REPORT_DIR / "Benchmark_Report_Round6.docx"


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


def add_table(doc, headers, data_rows, bold_cols=None):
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


def add_bullets(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.add_run(item)


def add_findings(doc, findings):
    for i, (title_text, desc) in enumerate(findings, 1):
        p = doc.add_paragraph()
        p.add_run(f"{i}. ").font.bold = True
        run_t = p.add_run(title_text)
        run_t.font.bold = True
        p.add_run(f" — {desc}")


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
    title = doc.add_heading("Benchmark Report — Round 6", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = sub.add_run("Bioasq-Medium-1M  |  1024 Dimensions  |  Standard_D32s_v6  |  Serial Only")
    run.font.size = Pt(14)
    run.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
    doc.add_paragraph()

    # ===== CONFIG SUMMARY IMAGE =====
    config_img = PLOTS_DIR / "00_config_summary.png"
    if config_img.exists():
        doc.add_heading("Configuration Summary", level=1)
        p = doc.add_paragraph()
        p.add_run(
            "The chart below summarises the full benchmark configuration — "
            "dataset properties, VM specification, PostgreSQL tuning parameters, "
            "and index build settings. Round 6 switches the dataset from Cohere "
            "(768-dim) to Bioasq (1024-dim) while keeping the same 1M vector count, "
            "D32s_v6 VM, and tuned PG configuration from Rounds 3–5, isolating the "
            "impact of dimensionality on search performance."
        )
        doc.add_picture(str(config_img), width=Inches(6.2))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        doc.add_paragraph()

    # ===== DATASET =====
    doc.add_heading("Dataset", level=1)
    add_table(doc,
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
    add_table(doc,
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
    doc.add_heading("PostgreSQL Tuning (Same as Rounds 3–5)", level=1)
    tune_rows = [[k, str(v)] for k, v in cfg["pg_tune"].items()]
    add_table(doc, ["Parameter", "Value"], tune_rows)

    # ===== INDEX CONFIGURATIONS =====
    doc.add_heading("Index Configurations", level=1)
    idx_rows = []
    for name, idx in indexes.items():
        bp = idx["build_params"]
        params_str = ", ".join(f"{k}={v}" for k, v in bp.items())
        size_gb = f'{idx["index_size_mb"] / 1024:.1f} GB'
        build_s = idx["build_time_s"]
        build_str = f"{build_s:.0f}s ({build_s / 60:.1f} min)"
        idx_rows.append([name, idx["index_type"], params_str, size_gb, build_str])
    add_table(doc,
        ["Name", "Type", "Build Params", "Size", "Build Time"],
        idx_rows,
    )

    # ===== SERIAL RESULTS =====
    doc.add_heading("Serial Results (1M vectors, 1024-dim, single-threaded)", level=1)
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
    add_table(doc, headers, sr_rows)

    # ===== RECALL-MATCHED QPS COMPARISON =====
    doc.add_heading("Recall-Matched QPS Comparison (HNSW vs DiskANN)", level=1)
    p = doc.add_paragraph()
    p.add_run("Comparing at the closest available recall levels:").italic = True
    doc.add_paragraph()

    recall_match = [
        ("~0.86", "ef=40 (0.8589)", "L=50 (0.8777)", "L=20 (0.8659)", "493", "407", "383", "+21%", "+29%"),
        ("~0.90", "ef=64 (0.8975)", "L=75 (0.9068)", "L=30 (0.8933)", "358", "316", "316", "+13%", "+13%"),
        ("~0.92", "ef=100 (0.9280)", "L=100 (0.9241)", "L=50 (0.9203)", "258", "257", "238", "≈0%", "+8%"),
        ("~0.94", "ef=128 (0.9401)", "L=150 (0.9426)", "L=75 (0.9407)", "213", "190", "181", "+12%", "+18%"),
        ("~0.95", "ef=200 (0.9573)", "L=200 (0.9540)", "L=100 (0.9516)", "150", "148", "145", "≈0%", "+3%"),
        ("~0.965", "ef=256 (0.9655)", "L=300 (0.9691)", "L=150 (0.9659)", "121", "99", "102", "+22%", "+19%"),
        ("~0.975", "ef=400 (0.9769)", "L=400 (0.9758)", "L=200 (0.9750)", "83", "74", "76", "+12%", "+9%"),
        ("~0.982", "ef=512 (0.9819)", "—", "L=300 (0.9828)", "66", "—", "50", "—", "+32%"),
        ("~0.987", "—", "—", "L=400 (0.9874)", "—", "—", "35", "—", "—"),
    ]
    add_table(doc,
        ["Recall Target", "HNSW (ef)", "DA-r32 (L)", "DA-r64 (L)",
         "HNSW QPS", "DA-r32 QPS", "DA-r64 QPS", "HNSW vs r32", "HNSW vs r64"],
        recall_match,
        bold_cols={7, 8},
    )

    # Key observation callout
    doc.add_heading("Key Observation", level=2)
    p = doc.add_paragraph()
    run = p.add_run("HNSW advantage is dramatically smaller on Bioasq than on Cohere.")
    run.font.bold = True
    run.font.color.rgb = RGBColor(0xC0, 0x39, 0x2B)
    doc.add_paragraph()
    add_bullets(doc, [
        "On Cohere 1M (Round 3), HNSW led by +23% to +97%.",
        "On Bioasq 1M (Round 6): at ~0.92 recall, HNSW and DiskANN-r32 are tied (258 vs 257 QPS).",
        "At ~0.95 recall: HNSW and DiskANN-r32 are tied (150 vs 148 QPS).",
        "HNSW's advantage ranges from ≈0% to +32%, far smaller than Cohere's +23% to +97%.",
        "DiskANN-r64 reaches higher max recall (0.9874) than HNSW at ef=512 (0.9819) within the tested range.",
    ])

    # ===== CROSS-DATASET COMPARISON =====
    doc.add_heading("Cross-Dataset Comparison: Round 3 (Cohere 768d) vs Round 6 (Bioasq 1024d)", level=1)
    p = doc.add_paragraph()
    p.add_run(
        "Both datasets are 1M vectors on the same VM with identical PG config. "
        "Differences: Bioasq is 1024-dim (vs 768), has 3,106 queries (vs 1,000), "
        "and different data distribution."
    )
    doc.add_paragraph()

    cross_data = [
        ("hnsw_m32", "ef=10", "1048", "999", "−5%", "0.8945", "0.6949", "−0.200"),
        ("hnsw_m32", "ef=100", "250", "258", "+3%", "0.9918", "0.9280", "−0.064"),
        ("hnsw_m32", "ef=256", "110", "121", "+10%", "0.9980", "0.9655", "−0.033"),
        ("hnsw_m32", "ef=512", "60", "66", "+10%", "0.9991", "0.9819", "−0.017"),
        ("diskann_r32", "L=10", "851", "773", "−9%", "0.8945", "0.7506", "−0.144"),
        ("diskann_r32", "L=100", "266", "257", "−3%", "0.9824", "0.9241", "−0.058"),
        ("diskann_r32", "L=200", "148", "148", "0%", "0.9912", "0.9540", "−0.037"),
        ("diskann_r32", "L=400", "70", "74", "+6%", "0.9950", "0.9758", "−0.019"),
        ("diskann_r64", "L=10", "563", "485", "−14%", "0.9436", "0.8228", "−0.121"),
        ("diskann_r64", "L=100", "152", "145", "−5%", "0.9931", "0.9516", "−0.042"),
        ("diskann_r64", "L=200", "74", "76", "+3%", "0.9971", "0.9750", "−0.022"),
        ("diskann_r64", "L=400", "33", "35", "+6%", "0.9988", "0.9874", "−0.011"),
    ]
    add_table(doc,
        ["Algorithm", "Param", "R3 QPS (Cohere)", "R6 QPS (Bioasq)", "QPS Δ",
         "R3 Recall", "R6 Recall", "Recall Δ"],
        cross_data,
        bold_cols={4, 7},
    )

    doc.add_heading("Cross-Dataset Observations", level=2)
    add_bullets(doc, [
        "Recall is substantially lower on Bioasq at every parameter setting. "
        "The 1024-dim data is harder to search — a direct consequence of the curse of dimensionality.",
        "QPS is surprisingly similar (within ±14%). The 33% more dimensions add compute cost "
        "per distance calculation, but this is partially offset by the 3× more queries providing "
        "better cache amortization.",
        "The recall gap shrinks at higher search effort — HNSW ef=512 loses 0.017 recall on Bioasq "
        "vs 0.200 at ef=10. The algorithms recover accuracy by doing more work, as expected.",
        "HNSW's recall drops more than DiskANN's at low search effort — HNSW ef=10 loses 0.200 recall "
        "while DiskANN-r32 L=10 loses 0.144. The Vamana graph (DiskANN) appears more resilient to "
        "the curse of dimensionality at greedy search depths.",
    ])

    # ===== RECALL-MATCHED CROSS-DATASET QPS =====
    doc.add_heading("Recall-Matched Cross-Dataset QPS Cost", level=2)
    p = doc.add_paragraph()
    p.add_run("How much QPS do you lose to reach the same recall on Bioasq?").italic = True
    doc.add_paragraph()

    qps_cost = [
        ("~0.90 HNSW", "ef=10 (1048)", "ef=64 (358)", "−66%"),
        ("~0.95 HNSW", "ef=20 (775)", "ef=200 (150)", "−81%"),
        ("~0.98 HNSW", "ef=40 (505)", "ef=512 (66)", "−87%"),
        ("~0.90 DA-r32", "L=10 (851)", "L=75 (316)", "−63%"),
        ("~0.95 DA-r32", "L=30 (563)", "L=200 (148)", "−74%"),
        ("~0.98 DA-r64", "L=30 (353)", "L=300 (50)", "−86%"),
    ]
    add_table(doc,
        ["Target Recall", "Cohere Algo/Param (QPS)", "Bioasq Algo/Param (QPS)", "QPS Cost"],
        qps_cost,
        bold_cols={3},
    )
    p = doc.add_paragraph()
    run = p.add_run(
        "To reach the same recall on Bioasq 1024-dim as Cohere 768-dim, "
        "QPS drops by 63–87%. Higher dimensionality is extremely costly for "
        "search quality at a given throughput level."
    )
    run.font.bold = True

    # ===== BUILD TIME & SIZE =====
    doc.add_heading("Build Time & Size Comparison (Cohere 768d → Bioasq 1024d, both 1M)", level=1)
    build_data = [
        ("hnsw_m32", "268s", "267s", "1.0×", "3.8 GB", "7.6 GB", "2.0×"),
        ("diskann_r32", "291s", "302s", "1.04×", "4.0 GB", "7.8 GB", "2.0×"),
        ("diskann_r64", "457s", "500s", "1.09×", "4.2 GB", "8.0 GB", "1.9×"),
    ]
    add_table(doc,
        ["Index", "R3 Time (768d)", "R6 Time (1024d)", "Growth",
         "R3 Size (768d)", "R6 Size (1024d)", "Growth"],
        build_data,
        bold_cols={3, 6},
    )
    add_bullets(doc, [
        "Build times are virtually identical despite 33% more dimensions. Graph construction "
        "cost is dominated by graph traversal overhead, not distance computation.",
        "Index sizes roughly double. The base vector data goes from 768×4=3,072 bytes to "
        "1024×4=4,096 bytes per vector — a 1.33× increase. Remaining growth is PG page overhead.",
    ])

    # ===== KEY FINDINGS =====
    doc.add_heading("Key Findings", level=1)
    add_findings(doc, [
        ("HNSW still wins, but barely",
         "On Bioasq 1024-dim, HNSW's advantage over DiskANN drops from +23–97% "
         "(Cohere) to ≈0–32%. At mid-recall (~0.92–0.95), HNSW and DiskANN-r32 are "
         "essentially tied."),
        ("Bioasq 1024-dim is a much harder search problem",
         "Achieving 0.98 recall requires ef=512 (max tested) on HNSW, versus only ef=40 on Cohere. "
         "The curse of dimensionality dominates: to reach the same recall, QPS drops 63–87%."),
        ("DiskANN handles higher dimensions relatively better",
         "HNSW recall drops 0.200 at ef=10 going from Cohere→Bioasq, while DiskANN-r32 drops 0.144 "
         "at L=10. The Vamana graph construction appears more resilient to higher dimensions."),
        ("DiskANN-r64 reaches the highest recall",
         "At L=400, DiskANN-r64 achieves 0.9874, exceeding HNSW's 0.9819 at ef=512 within the "
         "tested range. For applications requiring the absolute best recall, DiskANN-r64 offers "
         "a path to 0.987+ that HNSW cannot reach without very large ef values."),
        ("Build times are dimension-insensitive",
         "Build times are nearly identical between 768-dim (Cohere) and 1024-dim (Bioasq) at 1M vectors. "
         "Index sizes double due to stored vectors, but graph construction cost is unaffected."),
        ("Tail latency is a DiskANN weakness",
         "At high recall, DiskANN-r64 P99.9 reaches 57.7 ms (L=400) vs HNSW's 24.6 ms (ef=512 at "
         "lower recall). DiskANN's graph traversal has more variance, likely due to longer paths "
         "in the Vamana graph."),
        ("Dataset choice significantly impacts algorithm ranking",
         "The same hardware/config that showed HNSW with +23–97% advantages on Cohere shows it "
         "essentially tied with DiskANN on Bioasq. Benchmarking on a single dataset can be misleading."),
    ])

    # ===== CHARTS =====
    chart_names = {
        "01_recall_vs_qps.png": "Recall vs QPS (Pareto Frontier)",
        "02_build_time_and_size.png": "Index Build Time & Disk Footprint",
        "03_recall_qps_bubble.png": "Recall–QPS Bubble Chart",
        "04_recall_vs_p50.png": "Recall vs P50 (Median) Latency",
        "05_recall_vs_p95.png": "Recall vs P95 Latency",
        "06_recall_vs_p99.png": "Recall vs P99 Latency",
        "07_recall_vs_p999.png": "Recall vs P99.9 Latency",
        "08_combined_latency.png": "Combined Latency Overview",
        "10_concurrent_scaling.png": "Concurrent Scaling (serial only — placeholder)",
    }

    image_files = sorted(PLOTS_DIR.glob("*.png"))
    chart_images = [img for img in image_files if img.name != "00_config_summary.png"]

    if chart_images:
        doc.add_page_break()
        doc.add_heading("Charts", level=1)
        for img_path in chart_images:
            chart_title = chart_names.get(img_path.name, img_path.stem.replace("_", " ").title())
            doc.add_heading(chart_title, level=2)
            doc.add_picture(str(img_path), width=Inches(6.0))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            doc.add_paragraph()

    doc.save(str(OUTPUT_DOCX))
    print(f"Word document saved to: {OUTPUT_DOCX}")


if __name__ == "__main__":
    main()
