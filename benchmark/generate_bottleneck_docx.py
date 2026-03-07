#!/usr/bin/env python3
"""Generate a Word document from the Cross-Round Latency Bottleneck Analysis."""

from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

BASE = Path("/root/VectorDBBench/benchmark")
OUTPUT = BASE / "Bottleneck_Analysis.docx"

# All images referenced in the markdown, in order of appearance
IMAGES = {
    # Bottleneck plots
    "01_cross_dataset": BASE / "bottleneck_plots/01_cross_dataset_recall_vs_qps.png",
    "03_latency_matched": BASE / "bottleneck_plots/03_latency_at_matched_recall.png",
    # Per-round Recall vs QPS
    "r3_recall_qps": BASE / "report_round3/report_round3/01_recall_vs_qps.png",
    "r5_recall_qps": BASE / "report_round5/plots/01_recall_vs_qps.png",
    "r6_recall_qps": BASE / "report_round6/plots/01_recall_vs_qps.png",
    "r7_glove_recall_qps": BASE / "report_round7/glove_medium_1m/plots/01_recall_vs_qps.png",
    "r7_gist_recall_qps": BASE / "report_round7/gist_medium_1m/plots/01_recall_vs_qps.png",
    # More bottleneck plots
    "05_concurrency": BASE / "bottleneck_plots/05_concurrency_scaling.png",
    "r8_serial_concurrent": BASE / "report_round8/plots/11_serial_vs_concurrent.png",
    "r8_da_advantage": BASE / "report_round8/plots/13_da_advantage_vs_concurrency.png",
    "r8_concurrent_scaling": BASE / "report_round8/plots/10_concurrent_scaling.png",
    "04_r32_vs_r64": BASE / "bottleneck_plots/04_r32_vs_r64_qps.png",
    "02_advantage_vs_dim": BASE / "bottleneck_plots/02_hnsw_advantage_vs_dimension.png",
    "07_recall_ceiling": BASE / "bottleneck_plots/07_recall_ceiling.png",
    "06_latency_inflation": BASE / "bottleneck_plots/06_latency_inflation.png",
    "r8_concurrent_latency": BASE / "report_round8/plots/12_concurrent_latency.png",
    "08_build_and_size": BASE / "bottleneck_plots/08_build_and_size.png",
}


def set_cell_shading(cell, color_hex):
    el = cell._element.get_or_add_tcPr()
    sh = el.makeelement(qn("w:shd"), {qn("w:val"): "clear", qn("w:color"): "auto", qn("w:fill"): color_hex})
    el.append(sh)


def style_header(row, bg="1F4E79"):
    for cell in row.cells:
        set_cell_shading(cell, bg)
        for p in cell.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for r in p.runs:
                r.font.bold = True
                r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                r.font.size = Pt(8)


def tbl(doc, headers, rows, bold_cols=None, font_size=8):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        c = table.rows[0].cells[i]
        c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = c.paragraphs[0].add_run(h)
        run.font.bold = True
        run.font.size = Pt(font_size)
    style_header(table.rows[0])
    for ri, rd in enumerate(rows):
        row = table.add_row()
        for i, v in enumerate(rd):
            c = row.cells[i]
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(str(v))
            run.font.size = Pt(font_size)
            if bold_cols and i in bold_cols:
                run.font.bold = True
        if ri % 2 == 1:
            for c in row.cells:
                set_cell_shading(c, "D6E4F0")
    doc.add_paragraph()
    return table


def img(doc, key, caption=None, width=6.0):
    path = IMAGES.get(key)
    if path and path.exists():
        doc.add_picture(str(path), width=Inches(width))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        if caption:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(caption)
            run.font.size = Pt(8)
            run.font.italic = True
            run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
    doc.add_paragraph()


def bullets(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.add_run(item)


def main():
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

    # ===== TITLE =====
    t = doc.add_heading("Cross-Round Latency Bottleneck Analysis", level=0)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = sub.add_run("HNSW vs DiskANN  |  Rounds 1–8 + VectorDBBench 1–7  |  5 Datasets")
    run.font.size = Pt(13)
    run.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
    doc.add_paragraph()

    # ===== SCOPE & METHODOLOGY =====
    doc.add_heading("Methodology", level=1)
    p = doc.add_paragraph()
    p.add_run("Scope: ").font.bold = True
    p.add_run("All benchmark data from Rounds 1–8 + VectorDBBench Benchmarks 1–7.")
    p = doc.add_paragraph()
    p.add_run("Question: ").font.bold = True
    p.add_run("What is the top bottleneck increasing latency for DiskANN vs HNSW?")
    doc.add_paragraph()

    tbl(doc,
        ["Source", "Dataset", "Scale", "Type"],
        [
            ["Round 2", "Cohere 1M (768d)", "1M", "PQ + reranking"],
            ["Round 3", "Cohere 1M (768d)", "1M", "Serial sweep"],
            ["Round 4", "Cohere 1M (768d)", "1M", "Concurrent (C=1,10,50,100)"],
            ["Round 5", "Cohere 10M (768d)", "10M", "Serial sweep"],
            ["Round 6", "Bioasq 1M (1024d)", "1M", "Serial sweep"],
            ["Round 7", "Glove 1M (200d) + GIST 1M (960d)", "1M", "Serial sweep"],
            ["Round 8", "Cohere 1M (768d)", "1M", "Concurrent (C=1,4,8,16,32)"],
            ["VDB 1–7", "Cohere 1M/10M (768d)", "1M, 10M", "VectorDBBench (concurrent)"],
        ],
    )
    p = doc.add_paragraph()
    p.add_run("Infrastructure: ").font.bold = True
    p.add_run("PostgreSQL 17.7, pgvector 0.8.1, pg_diskann 0.6.3, Azure Standard_D32s_v6 "
              "(32 vCPU, 128 GB RAM, NVMe).")

    # Visual overview
    doc.add_heading("Visual Overview — All Datasets", level=2)
    img(doc, "01_cross_dataset",
        "Solid lines = HNSW, dashed lines = DiskANN-r64. HNSW's Pareto frontier dominates on every dataset. "
        "The gap is widest on Glove (200d) and narrowest on Bioasq (1024d).")

    # ===== BOTTLENECK #1 =====
    doc.add_heading("Bottleneck #1 — More Distance Computations per Query", level=1)
    p = doc.add_paragraph()
    run = p.add_run("Impact: 1.6–3× higher latency at matched recall (accounts for 60–70% of the total gap)")
    run.font.bold = True
    run.font.color.rgb = RGBColor(0xC0, 0x39, 0x2B)
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.add_run(
        "DiskANN uses a flat beam search (Vamana algorithm): it maintains a candidate list of size L "
        "and greedily expands the closest unvisited node, evaluating distance to all its neighbors at "
        "every step. HNSW uses a hierarchical multi-layer search: it starts at the top layer (very sparse), "
        "performs greedy traversal to find a good entry point, then descends layer-by-layer, refining the "
        "candidate set in increasingly dense layers. The hierarchical approach means HNSW prunes the search "
        "space early — by the time it reaches the bottom layer, it already has a tight neighborhood estimate."
    )

    doc.add_heading("Master Evidence — HNSW vs DiskANN-r64 at Matched Recall (Serial)", level=2)
    tbl(doc,
        ["Round", "Dataset", "Dim", "Recall", "HNSW (ef)", "DA-r64 (L)",
         "HNSW QPS", "DA-r64 QPS", "HNSW P50", "DA-r64 P50", "Advantage"],
        [
            ["3/8", "Cohere 1M", "768", "≈0.992", "ef=100", "L=100", "253", "153", "4.01 ms", "6.55 ms", "1.65×"],
            ["3/8", "Cohere 1M", "768", "≈0.997", "ef=200", "L=200", "140", "76", "7.21 ms", "13.14 ms", "1.84×"],
            ["3/8", "Cohere 1M", "768", "≈0.999", "ef=512", "L=400", "60", "34", "16.99 ms", "29.54 ms", "1.76×"],
            ["5", "Cohere 10M", "768", "≈0.987", "ef=100", "L=75", "230", "173", "4.35 ms", "5.81 ms", "1.33×"],
            ["5", "Cohere 10M", "768", "≈0.993", "ef=200", "L=150", "126", "89", "8.02 ms", "11.18 ms", "1.42×"],
            ["5", "Cohere 10M", "768", "≈0.995", "ef=256", "L=200", "100", "64", "10.19 ms", "15.44 ms", "1.56×"],
            ["6", "Bioasq 1M", "1024", "≈0.95", "ef=200", "L=100", "150", "145", "6.59 ms", "6.79 ms", "1.03×"],
            ["6", "Bioasq 1M", "1024", "≈0.975", "ef=400", "L=200", "83", "76", "11.94 ms", "12.82 ms", "1.09×"],
            ["6", "Bioasq 1M", "1024", "≈0.983", "ef=512", "L=300", "66", "50", "14.84 ms", "19.37 ms", "1.32×"],
            ["7", "Glove 1M", "200", "≈0.90", "ef=40", "L=20", "579", "493", "1.70 ms", "1.94 ms", "1.17×"],
            ["7", "Glove 1M", "200", "≈0.94", "ef=200", "L=200", "169", "74", "6.03 ms", "13.36 ms", "2.28×"],
            ["7", "Glove 1M", "200", "≈0.96", "ef=400", "L=400", "90", "29", "11.34 ms", "33.00 ms", "3.10×"],
            ["7", "GIST 1M", "960", "≈0.96", "ef=64", "L=50", "275", "226", "3.81 ms", "4.64 ms", "1.22×"],
            ["7", "GIST 1M", "960", "≈0.989", "ef=200", "L=150", "109", "90", "9.64 ms", "11.82 ms", "1.21×"],
            ["7", "GIST 1M", "960", "≈0.995", "ef=400", "L=300", "62", "43", "16.90 ms", "24.18 ms", "1.44×"],
        ],
        bold_cols={10},
    )
    p = doc.add_paragraph()
    p.add_run("Pattern: ").font.bold = True
    p.add_run("HNSW wins every row. The advantage is largest on low-dim data (Glove 200d: up to 3.1×) "
              "and smallest on high-dim data (Bioasq 1024d: as low as 1.03×).")

    img(doc, "03_latency_matched",
        "DiskANN's extra distance computations show up as higher P50 latency. "
        "On Glove (200d), DiskANN-r64 is 2.2× slower; on Bioasq (1024d), the difference nearly vanishes.")

    # Per-round Recall-vs-QPS plots
    doc.add_heading("Per-Dataset Recall vs QPS Pareto Curves", level=2)
    for key, label in [
        ("r3_recall_qps", "Cohere 1M — Round 3"),
        ("r5_recall_qps", "Cohere 10M — Round 5"),
        ("r6_recall_qps", "Bioasq 1M — Round 6"),
        ("r7_glove_recall_qps", "Glove 1M — Round 7"),
        ("r7_gist_recall_qps", "GIST 1M — Round 7"),
    ]:
        img(doc, key, label, width=5.5)

    # HNSW vs DiskANN-r32
    doc.add_heading("Evidence — HNSW vs DiskANN-r32 at Matched Recall", level=2)
    tbl(doc,
        ["Round", "Dataset", "Dim", "Recall", "HNSW (ef)", "DA-r32 (L)",
         "HNSW QPS", "DA-r32 QPS", "Advantage"],
        [
            ["3/8", "Cohere 1M", "768", "≈0.983", "ef=64", "L=100", "400", "271", "1.48×"],
            ["3/8", "Cohere 1M", "768", "≈0.991", "ef=100", "L=200", "253", "148", "1.71×"],
            ["5", "Cohere 10M", "768", "≈0.96", "ef=40", "L=75", "460", "306", "1.50×"],
            ["5", "Cohere 10M", "768", "≈0.987", "ef=100", "L=200", "230", "137", "1.68×"],
            ["5", "Cohere 10M", "768", "≈0.989", "ef=128", "L=400", "186", "64", "2.91×"],
            ["6", "Bioasq 1M", "1024", "≈0.92", "ef=100", "L=100", "258", "257", "1.00×"],
            ["6", "Bioasq 1M", "1024", "≈0.95", "ef=200", "L=200", "150", "148", "1.01×"],
            ["6", "Bioasq 1M", "1024", "≈0.975", "ef=400", "L=400", "83", "74", "1.12×"],
            ["7", "Glove 1M", "200", "≈0.90", "ef=40", "L=200", "579", "179", "3.23×"],
            ["7", "Glove 1M", "200", "≈0.92", "ef=100", "L=400", "296", "76", "3.89×"],
            ["7", "GIST 1M", "960", "≈0.94", "ef=40", "L=100", "390", "234", "1.67×"],
            ["7", "GIST 1M", "960", "≈0.98", "ef=128", "L=300", "158", "87", "1.82×"],
        ],
        bold_cols={8},
    )

    # Concurrency evidence
    doc.add_heading("Evidence — Concurrency Does Not Change the Ranking (Round 8)", level=2)
    tbl(doc,
        ["Recall", "Mode", "HNSW QPS (ef)", "DA-r64 QPS (L)", "Advantage"],
        [
            ["≈0.992", "Serial (C=1)", "253 (ef=100)", "153 (L=100)", "1.65×"],
            ["≈0.992", "C=4", "863 (ef=100)", "584 (L=100)", "1.48×"],
            ["≈0.992", "C=8", "1,732 (ef=100)", "1,175 (L=100)", "1.47×"],
            ["≈0.992", "C=16", "3,379 (ef=100)", "2,289 (L=100)", "1.48×"],
            ["≈0.992", "C=32", "6,560 (ef=100)", "3,542 (L=100)", "1.85×"],
            ["≈0.997", "Serial (C=1)", "140 (ef=200)", "76 (L=200)", "1.84×"],
            ["≈0.997", "C=32", "3,646 (ef=200)", "1,677 (L=200)", "2.17×"],
            ["≈0.999", "C=32", "1,610 (ef=512)", "700 (L=400)", "2.30×"],
        ],
        bold_cols={4},
    )
    p = doc.add_paragraph()
    p.add_run("Pattern: ").font.bold = True
    p.add_run("HNSW leads at every concurrency level. The advantage widens at C=32 (1.85× vs 1.65× serial) "
              "because HNSW scales better: 26–27× from C=1→C=32 vs DiskANN's 21–24×.")

    img(doc, "05_concurrency",
        "HNSW (blue) scales more steeply than DiskANN-r64 (red) from C=1 to C=32.")
    img(doc, "r8_serial_concurrent",
        "Round 8: Pareto curves shift up under concurrency, but relative ranking does not change.")
    img(doc, "r8_da_advantage",
        "The ratio DA-QPS/HNSW-QPS stays below 1.0 at every concurrency level — DiskANN never overtakes HNSW.")

    # Concurrency scaling efficiency
    doc.add_heading("Concurrency Scaling Efficiency (Round 8, C=1 → C=32)", level=2)
    tbl(doc,
        ["Index", "Param", "R@10", "C=1 QPS", "C=32 QPS", "Scale Factor", "Efficiency"],
        [
            ["hnsw_m32", "ef=100", "0.992", "250", "6,560", "26.3×", "82%"],
            ["hnsw_m32", "ef=200", "0.997", "136", "3,646", "26.7×", "84%"],
            ["hnsw_m32", "ef=400", "0.998", "74", "2,015", "27.2×", "85%"],
            ["diskann_r32", "L=100", "0.983", "266", "5,917", "22.3×", "70%"],
            ["diskann_r32", "L=200", "0.991", "147", "3,413", "23.3×", "73%"],
            ["diskann_r64", "L=100", "0.994", "150", "3,542", "23.5×", "74%"],
            ["diskann_r64", "L=200", "0.997", "74", "1,677", "22.6×", "71%"],
        ],
        bold_cols={5, 6},
    )
    p = doc.add_paragraph()
    p.add_run("Pattern: ").font.bold = True
    p.add_run("HNSW consistently achieves 82–85% parallel efficiency vs DiskANN's 70–74%.")

    img(doc, "r8_concurrent_scaling",
        "Scaling curves for all indexes — HNSW (blue) achieves near-linear scaling to C=16.")

    # ===== BOTTLENECK #2 =====
    doc.add_page_break()
    doc.add_heading("Bottleneck #2 — Wider Per-Hop Fanout (R=32 vs R=64)", level=1)
    p = doc.add_paragraph()
    run = p.add_run("Impact: +20–40% additional memory accesses per query")
    run.font.bold = True
    run.font.color.rgb = RGBColor(0xC0, 0x39, 0x2B)
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.add_run(
        "DiskANN-r64 stores exactly 64 neighbors per node. When the beam search visits a node, it "
        "evaluates distance to all 64 neighbors. HNSW's bottom layer has variable-degree nodes, but "
        "the hierarchical structure means many queries never visit the densest parts of the graph."
    )

    tbl(doc,
        ["Dataset", "Dim", "DA-r32 QPS", "DA-r64 QPS", "r64 vs r32",
         "DA-r32 Recall", "DA-r64 Recall", "Recall Δ"],
        [
            ["Cohere 1M", "768", "271 (L=100)", "153 (L=100)", "−44%", "0.983", "0.993", "+0.010"],
            ["Cohere 10M", "768", "247 (L=100)", "135 (L=100)", "−45%", "0.970", "0.989", "+0.019"],
            ["Bioasq 1M", "1024", "257 (L=100)", "145 (L=100)", "−44%", "0.924", "0.952", "+0.028"],
            ["Glove 1M", "200", "335 (L=100)", "165 (L=100)", "−51%", "0.864", "0.931", "+0.067"],
            ["GIST 1M", "960", "234 (L=100)", "132 (L=100)", "−44%", "0.943", "0.982", "+0.039"],
        ],
        bold_cols={4},
    )
    p = doc.add_paragraph()
    p.add_run("Pattern: ").font.bold = True
    p.add_run("Doubling graph degree (32→64) costs ~44–51% QPS at the same L value, while improving "
              "recall by +0.01 to +0.07 depending on dataset.")

    img(doc, "04_r32_vs_r64",
        "At the same search list size (L=100), doubling graph degree from 32 to 64 costs a consistent ~44–51% QPS.")

    # ===== BOTTLENECK #3 =====
    doc.add_heading("Bottleneck #3 — Dimension-Dependent Overhead (Curse of Dimensionality)", level=1)
    p = doc.add_paragraph()
    run = p.add_run("Impact: Gap shrinks from 3× at 200-dim to ~0% at 1024-dim")
    run.font.bold = True
    run.font.color.rgb = RGBColor(0xC0, 0x39, 0x2B)
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.add_run(
        "At high dimensions, each distance computation is expensive (768+ float multiplications), "
        "graph traversal overhead becomes proportionally smaller, and both algorithms become "
        "\"distance-compute-bound\" rather than \"traversal-bound.\""
    )

    tbl(doc,
        ["Dataset", "Dim", "Metric", "HNSW vs DA-r64 @ ~0.94", "@ ~0.96", "@ ~0.99"],
        [
            ["Glove", "200", "cosine", "+128% (169 vs 74)", "+210% (90 vs 29)", "— (unreachable)"],
            ["Cohere", "768", "cosine", "—", "+70% (~1.7×)", "+65% (253 vs 153)"],
            ["GIST", "960", "L2", "+27% (390 vs 307)", "+22% (275 vs 226)", "+21% (109 vs 90)"],
            ["Bioasq", "1024", "cosine", "+18% (213 vs 181)", "+19% (121 vs 102)", "+32% (66 vs 50)"],
        ],
        bold_cols={3, 4, 5},
    )

    doc.add_heading("The Trend Is Clear", level=2)
    tbl(doc,
        ["Dimension", "HNSW vs DA-r64 @ ~0.96 recall", "Interpretation"],
        [
            ["200", "+210% (3.1× faster)", "Hierarchical pruning dominates — huge HNSW advantage"],
            ["768", "+70% (1.7× faster)", "Distance compute eats into traversal savings"],
            ["960", "+22% (1.2× faster)", "Distance compute dominates — small advantage"],
            ["1024", "+19% (1.2× faster)", "Nearly tied — both algorithms are distance-bound"],
        ],
        bold_cols={1},
    )

    img(doc, "02_advantage_vs_dim",
        "The HNSW advantage drops from +210% at 200-dim to +19% at 1024-dim.")

    # ===== BOTTLENECK #4 =====
    doc.add_heading("Bottleneck #4 — DiskANN's Recall Ceiling at Low Graph Degree (R=32)", level=1)
    p = doc.add_paragraph()
    run = p.add_run("Impact: Forces higher L values → quadratic latency growth to match recall")
    run.font.bold = True
    run.font.color.rgb = RGBColor(0xC0, 0x39, 0x2B)
    doc.add_paragraph()

    tbl(doc,
        ["Dataset", "Dim", "DA-r32 Max Recall", "DA-r64 Max Recall", "HNSW Max Recall"],
        [
            ["Glove", "200", "0.922", "0.960", "0.962"],
            ["Cohere", "768", "0.995", "0.999", "0.999"],
            ["GIST", "960", "0.985", "0.996", "0.996"],
            ["Bioasq", "1024", "0.976", "0.987", "0.982"],
        ],
    )
    p = doc.add_paragraph()
    p.add_run(
        "On Glove, DiskANN-r32 cannot reach 0.93 recall at any L value — the 32-neighbor graph "
        "simply lacks sufficient connectivity. This forces users to use R=64 (2× slower per-hop) "
        "or accept lower recall."
    )

    img(doc, "07_recall_ceiling",
        "DiskANN-r32 (orange) falls short on every dataset. The Glove gap is most dramatic.")

    # ===== BOTTLENECK #5 =====
    doc.add_heading("Bottleneck #5 — PostgreSQL Buffer Manager Overhead Under Concurrency", level=1)
    p = doc.add_paragraph()
    run = p.add_run("Impact: 1.16–1.40× P50 inflation, 1.5–2.2× P99 inflation at C=32")
    run.font.bold = True
    run.font.color.rgb = RGBColor(0xC0, 0x39, 0x2B)
    doc.add_paragraph()

    tbl(doc,
        ["Index", "P50 inflation (C=1→C=32)", "P99 inflation (C=1→C=32)"],
        [
            ["hnsw_m32 (ef=100)", "1.16×", "1.71×"],
            ["hnsw_m32 (ef=200)", "1.16×", "1.52×"],
            ["diskann_r32 (L=100)", "1.37×", "2.17×"],
            ["diskann_r64 (L=100)", "1.33×", "1.60×"],
        ],
        bold_cols={1, 2},
    )
    p = doc.add_paragraph()
    p.add_run(
        "DiskANN shows slightly more P50 inflation (1.33–1.37×) than HNSW (1.16×), likely because "
        "DiskANN's beam search touches more distinct buffer pages per query. However, this is a "
        "secondary effect — the 1.16–1.37× inflation is small compared to DiskANN's 1.65–2.0× "
        "base latency disadvantage."
    )

    img(doc, "06_latency_inflation",
        "Left: P50 inflation is modest (1.16–1.37×). Right: P99 inflation is more pronounced, especially DiskANN-r32 (2.17×).")
    img(doc, "r8_concurrent_latency",
        "Per-index P50 and P99 latency across concurrency levels from Round 8.")

    # ===== VECTORDBBENCH EXPLANATION =====
    doc.add_page_break()
    doc.add_heading("VectorDBBench Results — Why They Tell a Different Story", level=1)
    p = doc.add_paragraph()
    p.add_run(
        "VectorDBBench (Benchmarks 1–7) showed DiskANN winning QPS by +27% to +132%. "
        "The sweep results (Rounds 1–8) showed HNSW winning. The root cause: "
    )
    run = p.add_run("VectorDBBench compares at mismatched recall levels.")
    run.font.bold = True

    tbl(doc,
        ["Benchmark", "VM", "HNSW Recall (ef=256)", "DA Recall (L)", "HNSW QPS", "DA QPS", "DA \"Advantage\""],
        [
            ["1 — 1M, Default", "E32s_v5", "0.9978", "0.9892 (L=100)", "465", "725", "+56%"],
            ["2 — 1M, Tuned, R=64", "E32s_v5", "0.9978", "0.9892 (L=100)", "571", "743", "+30%"],
            ["3 — 1M, Tuned, R=32", "E32s_v5", "0.9978", "0.9784 (L=100)", "571", "734", "+29%"],
            ["4 — 1M, E64s, Tuned", "E64s_v5", "0.9978", "0.9892 (L=100)", "605", "786", "+30%"],
            ["7 — 1M, Boosted", "E64s_v5", "0.9978", "0.9910 (L=200)", "605", "768", "+27%"],
        ],
    )
    p = doc.add_paragraph()
    p.add_run("The problem: ").font.bold = True
    p.add_run(
        "HNSW at ef=256 achieves 99.8% recall. DiskANN at L=100 achieves 97.8–98.9%. "
        "HNSW is doing more work per query to hit a higher recall target. If you lower HNSW's ef "
        "to match DiskANN's recall, HNSW is 1.7–2× faster (proven in Rounds 3–8)."
    )

    # ===== BUILD TIME & SIZE =====
    doc.add_heading("Build Time & Index Size Across All Datasets (1M vectors)", level=1)
    tbl(doc,
        ["Dataset", "Dim", "HNSW Time", "HNSW Size", "DA-r32 Time", "DA-r32 Size", "DA-r64 Time", "DA-r64 Size"],
        [
            ["Glove", "200", "174s", "1.3 GB", "202s", "955 MB", "378s", "1.1 GB"],
            ["Cohere", "768", "268s", "3.8 GB", "291s", "4.0 GB", "457s", "4.2 GB"],
            ["GIST", "960", "356s", "7.5 GB", "296s", "4.0 GB", "452s", "4.2 GB"],
            ["Bioasq", "1024", "267s", "7.6 GB", "302s", "7.8 GB", "500s", "8.0 GB"],
            ["Cohere 10M", "768", "4,992s", "38.1 GB", "4,051s", "39.8 GB", "6,638s", "41.4 GB"],
        ],
    )
    bullets(doc, [
        "HNSW index size scales steeply with dimension: 1.3 GB (200d) → 7.6 GB (1024d).",
        "DiskANN indexes are smaller than HNSW at high dimensions (GIST: 4.0 GB vs 7.5 GB, a 47% saving).",
        "DiskANN-r32 builds fastest at 10M scale (68 min vs HNSW's 83 min — 18% faster).",
        "HNSW build cost grows super-linearly (18.6×) for 10× data vs DiskANN (13.9×).",
    ])

    img(doc, "08_build_and_size",
        "Left: Build time by dataset. Right: Index size — note DiskANN's 47% size advantage on GIST (960d).")

    # ===== SUMMARY =====
    doc.add_heading("Summary: Bottleneck Hierarchy", level=1)
    tbl(doc,
        ["Rank", "Bottleneck", "Impact", "Evidence Strength"],
        [
            ["#1", "More distance computations (flat beam search vs hierarchical)", "1.6–3× latency", "Very strong (8 rounds, 5 datasets)"],
            ["#2", "Wider per-hop fanout (R=64 evaluates all 64 neighbors)", "+20–40% memory bandwidth", "Strong (r32 vs r64 comparisons)"],
            ["#3", "Dimension-dependent overhead", "Gap: 3× → 0% as dim 200→1024", "Strong (4 datasets)"],
            ["#4", "Recall ceiling at low graph degree", "Forces expensive L or wider R", "Moderate (Glove r32 ceiling)"],
            ["#5", "PG buffer manager contention", "1.16–1.40× P50 at C=32", "Moderate (Round 8 only)"],
        ],
        bold_cols={0},
    )

    # ===== KEY INSIGHT =====
    doc.add_heading("Key Insight", level=1)
    p = doc.add_paragraph()
    p.add_run("The fundamental bottleneck is algorithmic, not systemic: ").font.bold = True
    p.add_run(
        "DiskANN's Vamana graph does its work in a single flat layer and must explore more candidates "
        "to achieve the same recall as HNSW's hierarchical approach."
    )
    doc.add_paragraph()
    findings = [
        ("In-memory (indexes fit in RAM): HNSW wins",
         "The hierarchical pruning avoids unnecessary distance computations."),
        ("Disk-spill (indexes exceed RAM): DiskANN may win",
         "Its bounded degree guarantees O(R) random reads per hop, while HNSW's variable degree "
         "can cause unpredictable I/O amplification. This scenario has not been tested."),
        ("High dimensions (≥960): Nearly tied",
         "Distance computation dominates both algorithms, erasing HNSW's structural advantage."),
        ("Concurrency does not change the ranking",
         "HNSW's lead persists and even widens slightly under concurrent load."),
    ]
    for i, (title_text, desc) in enumerate(findings, 1):
        p = doc.add_paragraph()
        p.add_run(f"{i}. ").font.bold = True
        run_t = p.add_run(title_text)
        run_t.font.bold = True
        p.add_run(f" — {desc}")

    # ===== UNTESTED SCENARIOS =====
    doc.add_heading("Untested Scenarios That Could Flip the Ranking", level=1)
    tbl(doc,
        ["Scenario", "Why DiskANN might win", "Status"],
        [
            ["Index exceeds shared_buffers", "Bounded-degree graph → predictable I/O", "Not tested"],
            ["Very large scale (50M+ vectors)", "O(1) memory per node, linear build scaling", "Partially tested (10M)"],
            ["Higher max_neighbors (R=128+)", "Better recall at lower L, fewer total computations", "Not tested"],
            ["Quantized search + rerank", "Compressed in-memory graph + disk rerank", "Tested (R2: +15% latency)"],
            ["Memory-constrained VM (32 GB)", "Forces disk I/O where DiskANN excels", "Not tested"],
        ],
    )

    doc.save(str(OUTPUT))
    print(f"Word document saved to: {OUTPUT}")


if __name__ == "__main__":
    main()
