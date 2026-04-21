#!/usr/bin/env python3
"""Generate Word document: HNSW vs DiskANN Baseline vs perf_opt_1.

Data sources:
  - HNSW M=32: results_hnsw_baseline
  - DiskANN baseline (main, prefetch ON): results_main_baseline_v2
  - DiskANN perf_opt_1: results_perf_opt_1_v2
All on Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10).
"""

import os
from docx import Document
from docx.shared import Inches, Pt
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PLOTS_DIR  = os.path.join(SCRIPT_DIR, "plots")
chart_count = 0


def add_heading(doc, text, level=1):
    doc.add_heading(text, level=level)

def add_para(doc, text, bold=False, italic=False, size=None):
    p = doc.add_paragraph()
    run = p.add_run(text)
    if bold:  run.bold = True
    if italic: run.italic = True
    if size:  run.font.size = Pt(size)
    return p

def make_table(doc, headers, rows):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = h
        for p in cell.paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.size = Pt(9)
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = table.rows[r_idx + 1].cells[c_idx]
            cell.text = str(val)
            for p in cell.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(9)
    return table

def add_chart(doc, filename, width=6.0):
    global chart_count
    path = os.path.join(PLOTS_DIR, filename)
    if os.path.exists(path):
        doc.add_picture(path, width=Inches(width))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        chart_count += 1
    else:
        add_para(doc, f"[Chart not found: {filename}]", italic=True)


def build_doc():
    doc = Document()

    # ── Title ────────────────────────────────────────────────────────────
    add_heading(doc, "HNSW vs DiskANN Baseline vs perf_opt_1: In-Memory Benchmark", level=1)
    add_para(doc, (
        "Date: 2026-04-15\n"
        "VM: Azure Standard_D32s_v6 (32 vCPU, 128 GB RAM, NVMe SSD)\n"
        "Dataset: Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10, 1000 queries)\n"
        "PostgreSQL 17.7: pgvector 0.8.1 (AVX-512), pg_diskann\n"
        "Methodology: 5 runs per point (median), 1000 warmup queries, 30s per concurrency level\n"
        "Config: shared_buffers=32GB, huge_pages=on, jit=off (full in-memory)"
    ), size=10)

    # ── Summary ──────────────────────────────────────────────────────────
    add_heading(doc, "Summary", level=2)
    add_para(doc, (
        "This report compares pgvector HNSW M=32 against pg_diskann on two branches: "
        "the main baseline (prefetch ON) and perf_opt_1 (prealloc_neigh optimization). "
        "Both R=32 and R=64 graph configurations are tested. All indexes fit entirely "
        "in shared buffers (32 GB), making this a pure in-memory comparison."
    ))
    add_para(doc, (
        "Key findings: (1) perf_opt_1 improves DiskANN serial throughput by 17-22% "
        "over baseline for R=32 and 12-22% for R=64; (2) perf_opt_1 builds 14-16% "
        "faster than baseline; (3) HNSW remains 1.2-1.9x faster than the best DiskANN "
        "config in serial mode; (4) Under concurrency (C=32), DiskANN is within 2-10% "
        "of HNSW at low recall but trails significantly at high recall."
    ))

    # ── 1. Build Metrics ─────────────────────────────────────────────────
    add_heading(doc, "1. Build Metrics", level=2)
    make_table(doc,
        ["Index", "Branch", "Build Time (s)", "Index Size (GB)"],
        [
            ["HNSW M=32 (ef_c=256)", "pgvector", "254.9", "3.81"],
            ["DiskANN R=32 (ib=200)", "main baseline", "292.5", "3.98"],
            ["DiskANN R=64 (ib=200)", "main baseline", "465.2", "4.15"],
            ["DiskANN R=32 (ib=200)", "perf_opt_1", "250.3", "3.98"],
            ["DiskANN R=64 (ib=200)", "perf_opt_1", "389.0", "4.15"],
        ])
    add_para(doc, (
        "perf_opt_1 reduces build time by 14% for R=32 (250s vs 293s) and 16% for R=64 "
        "(389s vs 465s) compared to baseline. Index sizes are identical between branches. "
        "HNSW M=32 builds in 255s (comparable to Opt1 R=32) with the smallest index (3.81 GB)."
    ))
    add_chart(doc, "build_metrics.png")

    # ── 2. Serial Query Performance ──────────────────────────────────────
    add_heading(doc, "2. Serial Query Performance (Single Client)", level=2)

    # 2.1 DiskANN R=32: Baseline vs Opt1
    add_heading(doc, "2.1 DiskANN R=32: Baseline vs perf_opt_1 (Serial)", level=3)
    make_table(doc,
        ["SV", "Baseline QPS", "Opt1 QPS", "Speedup", "Base Recall", "Opt1 Recall"],
        [
            ["10",  "826",  "971",  "+17.6%", "0.890", "0.892"],
            ["20",  "658",  "796",  "+21.0%", "0.927", "0.931"],
            ["30",  "555",  "669",  "+20.5%", "0.946", "0.951"],
            ["50",  "422",  "512",  "+21.3%", "0.966", "0.966"],
            ["75",  "325",  "390",  "+20.0%", "0.977", "0.976"],
            ["100", "264",  "317",  "+20.1%", "0.983", "0.983"],
            ["150", "185",  "227",  "+22.7%", "0.989", "0.989"],
            ["200", "144",  "172",  "+19.4%", "0.992", "0.991"],
            ["300", "93",   "114",  "+22.6%", "0.994", "0.995"],
            ["400", "67",   "81",   "+20.9%", "0.995", "0.996"],
        ])
    add_para(doc, (
        "perf_opt_1 delivers a consistent 17-23% speedup over baseline across all SV values "
        "for R=32, with no change in recall. The improvement is uniform, indicating the "
        "prealloc_neigh optimization reduces per-node overhead evenly."
    ))

    # 2.2 DiskANN R=64: Baseline vs Opt1
    add_heading(doc, "2.2 DiskANN R=64: Baseline vs perf_opt_1 (Serial)", level=3)
    make_table(doc,
        ["SV", "Baseline QPS", "Opt1 QPS", "Speedup", "Base Recall", "Opt1 Recall"],
        [
            ["10",  "528",  "646",  "+22.3%", "0.948", "0.946"],
            ["20",  "414",  "506",  "+22.2%", "0.972", "0.971"],
            ["30",  "342",  "414",  "+21.1%", "0.982", "0.982"],
            ["50",  "250",  "304",  "+21.6%", "0.990", "0.989"],
            ["75",  "186",  "224",  "+20.4%", "0.992", "0.993"],
            ["100", "146",  "177",  "+21.2%", "0.993", "0.994"],
            ["150", "97",   "117",  "+20.6%", "0.996", "0.997"],
            ["200", "73",   "86",   "+17.8%", "0.997", "0.997"],
            ["300", "45",   "52",   "+15.6%", "0.999", "0.999"],
            ["400", "32",   "36",   "+12.5%", "0.999", "0.999"],
        ])
    add_para(doc, (
        "R=64 shows a 12-22% speedup with Opt1, slightly lower at very high SV values "
        "(sv >= 200) where the larger graph's per-hop cost dominates. At sv=400, the "
        "improvement is 12.5% vs 20.9% for R=32."
    ))

    # 2.3 All configs: QPS vs Recall
    add_heading(doc, "2.3 Serial QPS vs Recall (All Configurations)", level=3)
    make_table(doc,
        ["Recall", "HNSW M=32", "Base R=32", "Base R=64", "Opt1 R=32", "Opt1 R=64"],
        [
            ["~0.89",  "1,177 (ef=10)", "826 (sv=10)",  "528 (sv=10)",  "971 (sv=10)",  "646 (sv=10)"],
            ["~0.93",  "871 (ef=20)",   "658 (sv=20)",  "-",            "796 (sv=20)",  "-"],
            ["~0.95",  "871 (ef=20)",   "555 (sv=30)",  "-",            "669 (sv=30)",  "-"],
            ["~0.977", "583 (ef=40)",   "325 (sv=75)",  "342 (sv=30)", "390 (sv=75)",  "414 (sv=30)"],
            ["~0.983", "420 (ef=64)",   "264 (sv=100)", "-",            "317 (sv=100)", "-"],
            ["~0.989", "290 (ef=100)",  "185 (sv=150)", "250 (sv=50)", "227 (sv=150)", "304 (sv=50)"],
            ["~0.992", "290 (ef=100)",  "144 (sv=200)", "186 (sv=75)", "172 (sv=200)", "224 (sv=75)"],
            ["~0.994", "232 (ef=128)",  "93 (sv=300)",  "146 (sv=100)","114 (sv=300)", "177 (sv=100)"],
            ["~0.997", "159 (ef=200)",  "67 (sv=400)",  "73 (sv=200)", "81 (sv=400)",  "86 (sv=200)"],
            ["~0.999", "84 (ef=400)",   "-",             "32 (sv=400)", "-",             "36 (sv=400)"],
        ])
    add_chart(doc, "qps_vs_recall_serial.png")

    # 2.4 HNSW vs Best DiskANN
    add_heading(doc, "2.4 HNSW vs Best DiskANN at Comparable Recall (Serial)", level=3)
    make_table(doc,
        ["Recall", "HNSW QPS", "Best DiskANN", "Config", "HNSW/DA"],
        [
            ["~0.897", "1,177", "971",  "Opt1 R=32 sv=10",  "1.21x"],
            ["~0.944", "871",   "669",  "Opt1 R=32 sv=30",  "1.30x"],
            ["~0.978", "583",   "414",  "Opt1 R=64 sv=30",  "1.41x"],
            ["~0.987", "420",   "317",  "Opt1 R=32 sv=100", "1.33x"],
            ["~0.989", "290",   "304",  "Opt1 R=64 sv=50",  "0.95x"],
            ["~0.992", "290",   "227",  "Opt1 R=32 sv=150", "1.28x"],
            ["~0.997", "159",   "86",   "Opt1 R=64 sv=200", "1.85x"],
            ["~0.999", "84",    "36",   "Opt1 R=64 sv=400", "2.33x"],
        ])
    add_para(doc, (
        "HNSW is 1.2-2.3x faster than the best DiskANN config at most recall levels. "
        "At ~0.989, Opt1 R=64 (sv=50, 304 QPS) slightly beats HNSW (ef=100, 290 QPS). "
        "The gap widens dramatically at high recall (>0.995) where DiskANN needs "
        "disproportionately larger search lists."
    ))
    add_chart(doc, "hnsw_vs_best_diskann_serial.png")

    # 2.5 Opt1 Speedup chart
    add_heading(doc, "2.5 perf_opt_1 Speedup over Baseline (Serial)", level=3)
    add_chart(doc, "opt1_speedup_serial.png")

    # ── 3. Latency ───────────────────────────────────────────────────────
    add_heading(doc, "3. Serial Latency (P50/P99, ms)", level=2)

    add_heading(doc, "3.1 R=32: HNSW vs Baseline vs Opt1 Latency", level=3)
    make_table(doc,
        ["SV/ef", "HNSW P50/P99", "Base R=32 P50/P99", "Opt1 R=32 P50/P99",
         "Opt1 P50 Improvement"],
        [
            ["10",  "0.82 / 1.36", "1.17 / 1.82", "1.00 / 1.50", "-15%"],
            ["20",  "1.13 / 1.72", "1.49 / 2.29", "1.24 / 1.84", "-17%"],
            ["30",  "- / -",       "1.78 / 2.57", "1.48 / 2.21", "-17%"],
            ["50",  "1.72 / 2.49", "2.37 / 3.19", "1.94 / 2.71", "-18%"],
            ["75",  "- / -",       "3.09 / 3.89", "2.58 / 3.30", "-17%"],
            ["100", "2.42 / 3.27", "3.82 / 4.79", "3.17 / 3.98", "-17%"],
            ["150", "3.49 / 4.74", "5.44 / 6.77", "4.49 / 5.61", "-17%"],
            ["200", "- / -",       "7.04 / 8.83", "5.88 / 7.66", "-16%"],
            ["300", "6.41 / 8.55", "10.84 / 14.30","8.82 / 12.32","-19%"],
            ["400", "- / -",       "15.03 / 20.34","12.61 / 17.58","-16%"],
        ])
    add_para(doc, (
        "Opt1 reduces DiskANN R=32 P50 latency by 15-19% across all SV values. "
        "HNSW remains the latency leader, with 30-45% lower P50 than baseline R=32 "
        "and 15-30% lower than Opt1 R=32 at comparable recall."
    ))
    add_chart(doc, "latency_comparison.png")
    add_chart(doc, "p50_vs_recall_serial.png")
    add_chart(doc, "p99_vs_recall_serial.png")

    # ── 4. Concurrent Performance ────────────────────────────────────────
    add_heading(doc, "4. Concurrent Query Performance (C=32)", level=2)

    add_heading(doc, "4.1 DiskANN R=32 Concurrent: Baseline vs Opt1", level=3)
    make_table(doc,
        ["SV", "Baseline C=32", "Opt1 C=32", "Speedup"],
        [
            ["10",  "10,295", "11,160", "+8.4%"],
            ["20",  "10,402", "10,896", "+4.7%"],
            ["30",  "10,030", "10,769", "+7.4%"],
            ["50",  "7,966",  "8,588",  "+7.8%"],
            ["75",  "6,936",  "7,570",  "+9.1%"],
            ["100", "5,932",  "6,252",  "+5.4%"],
            ["150", "4,611",  "5,032",  "+9.1%"],
            ["200", "3,435",  "3,767",  "+9.7%"],
            ["300", "2,234",  "2,392",  "+7.1%"],
            ["400", "1,551",  "1,652",  "+6.5%"],
        ])
    add_para(doc, (
        "Under concurrency (C=32), Opt1 R=32 shows a 5-10% improvement over baseline. "
        "The concurrent speedup is smaller than the serial speedup (17-23%), as buffer "
        "contention becomes the dominant bottleneck under high concurrency."
    ))

    add_heading(doc, "4.2 DiskANN R=64 Concurrent: Baseline vs Opt1", level=3)
    make_table(doc,
        ["SV", "Baseline C=32", "Opt1 C=32", "Speedup"],
        [
            ["10",  "9,638",  "10,631", "+10.3%"],
            ["20",  "8,114",  "9,051",  "+11.6%"],
            ["30",  "7,069",  "7,902",  "+11.8%"],
            ["50",  "5,839",  "6,151",  "+5.3%"],
            ["75",  "4,566",  "5,096",  "+11.6%"],
            ["100", "3,448",  "3,887",  "+12.7%"],
            ["150", "2,301",  "2,507",  "+8.9%"],
            ["200", "1,601",  "1,764",  "+10.2%"],
            ["300", "977",    "1,022",  "+4.6%"],
            ["400", "662",    "704",    "+6.3%"],
        ])
    add_para(doc, (
        "R=64 concurrent speedup from Opt1 is 5-13%, slightly higher than R=32's 5-10%. "
        "The larger graph benefits more from the prealloc_neigh optimization because "
        "R=64 has more neighbor allocations per hop."
    ))

    add_heading(doc, "4.3 HNSW vs All DiskANN Concurrent (C=32)", level=3)
    make_table(doc,
        ["Recall", "HNSW C=32", "Base R=32", "Base R=64", "Opt1 R=32", "Opt1 R=64"],
        [
            ["~0.89",  "12,027", "10,295", "-",      "11,160", "-"],
            ["~0.93",  "11,777", "10,402", "-",      "10,896", "-"],
            ["~0.95",  "11,098", "10,030", "-",      "10,769", "-"],
            ["~0.977", "11,098", "6,936",  "7,069",  "7,570",  "7,902"],
            ["~0.983", "9,775",  "5,932",  "-",      "6,252",  "-"],
            ["~0.989", "7,215",  "4,611",  "5,839",  "5,032",  "6,151"],
            ["~0.992", "7,215",  "3,435",  "4,566",  "3,767",  "5,096"],
            ["~0.994", "5,813",  "2,234",  "3,448",  "2,392",  "3,887"],
            ["~0.997", "4,081",  "1,551",  "1,601",  "1,652",  "1,764"],
            ["~0.999", "2,264",  "-",      "662",    "-",      "704"],
        ])
    add_chart(doc, "qps_vs_recall_concurrent.png")
    add_chart(doc, "opt1_speedup_concurrent.png")

    # ── 5. Key Findings ─────────────────────────────────────────────────
    add_heading(doc, "5. Key Findings", level=2)

    findings = [
        ("perf_opt_1 delivers 17-23% serial speedup for R=32.",
         "The prealloc_neigh optimization consistently improves DiskANN R=32 throughput "
         "by 17-23% across all search list values, with identical recall. R=64 sees "
         "12-22% improvement, slightly lower at high SV values."),

        ("perf_opt_1 builds 14-16% faster.",
         "Opt1 R=32 builds in 250s vs baseline's 293s (14% faster). Opt1 R=64 builds "
         "in 389s vs baseline's 465s (16% faster). Index sizes are identical."),

        ("Concurrent improvement is smaller: 5-13%.",
         "Under C=32 concurrency, Opt1 shows 5-10% improvement for R=32 and 5-13% for "
         "R=64, compared to 17-23% and 12-22% in serial mode. Buffer contention under "
         "high concurrency limits the impact of per-node optimizations."),

        ("HNSW still leads DiskANN by 1.2-2.3x in serial mode.",
         "Even with Opt1, HNSW is 1.2x faster at low recall (~0.89) and 1.9-2.3x faster "
         "at high recall (>0.995). At ~0.989, DiskANN R=64 (Opt1, sv=50, 304 QPS) "
         "slightly exceeds HNSW (ef=100, 290 QPS), the only crossover point."),

        ("Latency improves by 15-19% with Opt1.",
         "P50 latency drops 15-19% for R=32 across all SV values. HNSW still has "
         "30-45% lower P50 than baseline and 15-30% lower than Opt1 at comparable recall."),

        ("This is an in-memory comparison.",
         "With 32 GB shared_buffers and ~4 GB indexes, everything is in memory. "
         "DiskANN's disk-friendly design advantage is not exercised. On disk-resident "
         "workloads, DiskANN would likely perform better relative to HNSW."),
    ]

    for i, (title, body) in enumerate(findings, 1):
        p = doc.add_paragraph()
        run_num = p.add_run(f"{i}. ")
        run_num.bold = True
        run_num.font.size = Pt(10)
        run_title = p.add_run(title + " ")
        run_title.bold = True
        run_title.font.size = Pt(10)
        run_body = p.add_run(body)
        run_body.font.size = Pt(10)

    return doc


if __name__ == "__main__":
    doc = build_doc()
    out_path = os.path.join(SCRIPT_DIR, "hnsw_vs_baseline_vs_opt1_report.docx")
    doc.save(out_path)
    size_kb = os.path.getsize(out_path) / 1024
    print(f"Wrote {out_path}")
    print(f"File size: {size_kb:.0f} KB, charts: {chart_count}")
