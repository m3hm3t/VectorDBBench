#!/usr/bin/env python3
"""Generate Word document from report_prealloc_v3.md."""

import os
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

OUT_PATH = os.path.join(os.path.dirname(__file__), "report_prealloc_v3.docx")


def set_narrow_margins(doc):
    for s in doc.sections:
        s.top_margin = Cm(1.5)
        s.bottom_margin = Cm(1.5)
        s.left_margin = Cm(2.0)
        s.right_margin = Cm(2.0)


def h(doc, text, level=1):
    hd = doc.add_heading(text, level=level)
    for r in hd.runs:
        r.font.color.rgb = RGBColor(0x1B, 0x3A, 0x5C)


def p(doc, text, bold=False, size=9, after=4):
    para = doc.add_paragraph()
    para.paragraph_format.space_after = Pt(after)
    run = para.add_run(text)
    run.font.size = Pt(size)
    run.bold = bold
    return para


def tbl(doc, headers, rows, font=8):
    t = doc.add_table(rows=1 + len(rows), cols=len(headers))
    t.style = "Light Grid Accent 1"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, hdr in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = hdr
        for pr in c.paragraphs:
            pr.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for r in pr.runs:
                r.bold = True
                r.font.size = Pt(font)
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            c = t.rows[ri + 1].cells[ci]
            c.text = str(val)
            for pr in c.paragraphs:
                pr.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for r in pr.runs:
                    r.font.size = Pt(font)
    return t


def build():
    doc = Document()
    set_narrow_margins(doc)
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10)

    # Title
    title = doc.add_heading("Pre-allocate Neighbor List Vec — Benchmark Report", level=0)
    for r in title.runs:
        r.font.color.rgb = RGBColor(0x1B, 0x3A, 0x5C)

    # Test Setup
    h(doc, "Test Setup")
    tbl(doc,
        ["Item", "Value"],
        [
            ["VM", "pg-diskann-vm-d32v6-auseast-2 (Standard_D32s_v6, 32 vCPU, 128 GB)"],
            ["Region", "Australia East"],
            ["CPU", "Intel Xeon Platinum 8573C"],
            ["PostgreSQL", "17.7 (pgenv)"],
            ["pg_diskann", "0.7.0"],
            ["pgvector", "0.8.1"],
            ["Dataset", "Cohere-Medium-1M (768-dim, cosine, 1M vectors, K=10)"],
            ["Runs per point", "5 (median taken)"],
            ["Baseline branch", "main"],
            ["Optimized branch", "mehmet/prealloc_neigh (commit d5e7bd5)"],
        ])
    p(doc, "Same-VM A/B comparison — both branches built and tested on the identical machine with identical PG configuration. Indexes dropped and rebuilt fresh for each branch.", size=9)

    # Change Under Test
    h(doc, "Change Under Test")
    p(doc, "Single commit — pre-allocate the Vec in PgNeighborAccessor::get_neighbors with max_neighbors capacity to avoid per-call reallocation:", size=9)
    p(doc, "Before (main): let mut vec_neighbors = Vec::new();\nAfter (prealloc): let max_neighbors = self.provider.params.orig.max_neighbors as usize;\n                   let mut vec_neighbors = Vec::with_capacity(max_neighbors);", size=8, after=6)

    # Index Build Times
    h(doc, "Index Build Times")
    tbl(doc,
        ["Index", "Baseline", "Prealloc", "Change"],
        [
            ["diskann_r32", "259.8s", "258.1s", "-0.7%"],
            ["diskann_r64", "417.8s", "400.1s", "-4.2%"],
        ])
    p(doc, "")

    # Serial — R32
    h(doc, "Serial Query Performance", level=1)
    h(doc, "diskann_r32", level=2)
    tbl(doc,
        ["L_is", "Base QPS", "Pre QPS", "Change", "Base R@10", "Pre R@10", "Base P50", "Pre P50"],
        [
            ["10", "942", "973", "+3.3%", "0.8867", "0.8986", "1.03ms", "0.99ms"],
            ["20", "760", "784", "+3.1%", "0.9265", "0.9354", "1.29ms", "1.25ms"],
            ["30", "613", "649", "+5.8%", "0.9477", "0.9519", "1.61ms", "1.53ms"],
            ["50", "476", "496", "+4.4%", "0.9664", "0.9700", "2.10ms", "2.02ms"],
            ["75", "373", "379", "+1.6%", "0.9770", "0.9777", "2.70ms", "2.66ms"],
            ["100", "298", "307", "+3.3%", "0.9835", "0.9830", "3.39ms", "3.29ms"],
            ["150", "213", "212", "-0.5%", "0.9890", "0.9890", "4.75ms", "4.75ms"],
            ["200", "166", "163", "-1.6%", "0.9914", "0.9912", "6.12ms", "6.18ms"],
            ["300", "108", "110", "+1.6%", "0.9942", "0.9943", "9.27ms", "9.13ms"],
            ["400", "78", "79", "+2.2%", "0.9952", "0.9953", "13.03ms", "12.73ms"],
            ["Average", "", "", "+2.3%", "", "", "", ""],
        ])
    p(doc, "")

    # Serial — R64
    h(doc, "diskann_r64", level=2)
    tbl(doc,
        ["L_is", "Base QPS", "Pre QPS", "Change", "Base R@10", "Pre R@10", "Base P50", "Pre P50"],
        [
            ["10", "623", "639", "+2.6%", "0.9441", "0.9464", "1.58ms", "1.54ms"],
            ["20", "485", "496", "+2.4%", "0.9691", "0.9726", "2.04ms", "2.01ms"],
            ["30", "397", "411", "+3.4%", "0.9804", "0.9814", "2.51ms", "2.43ms"],
            ["50", "291", "298", "+2.4%", "0.9885", "0.9886", "3.43ms", "3.38ms"],
            ["75", "215", "222", "+3.3%", "0.9920", "0.9918", "4.67ms", "4.53ms"],
            ["100", "167", "174", "+4.5%", "0.9933", "0.9930", "6.02ms", "5.74ms"],
            ["150", "114", "116", "+1.9%", "0.9964", "0.9964", "8.74ms", "8.56ms"],
            ["200", "83", "85", "+2.3%", "0.9970", "0.9969", "12.18ms", "11.89ms"],
            ["300", "52", "53", "+2.9%", "0.9983", "0.9984", "19.60ms", "19.02ms"],
            ["400", "36", "37", "+1.7%", "0.9987", "0.9988", "27.96ms", "27.24ms"],
            ["Average", "", "", "+2.7%", "", "", "", ""],
        ])

    doc.add_page_break()

    # Concurrent
    h(doc, "Concurrent Query Performance", level=1)

    for title_text, rows_data in [
        ("diskann_r32 — C=16", [
            ["10", "12,238", "12,526", "+2.4%"], ["20", "10,562", "10,834", "+2.6%"],
            ["30", "8,917", "9,155", "+2.7%"], ["50", "6,779", "7,000", "+3.3%"],
            ["75", "5,258", "5,382", "+2.4%"], ["100", "4,226", "4,340", "+2.7%"],
            ["150", "3,076", "3,150", "+2.4%"], ["200", "2,366", "2,425", "+2.5%"],
            ["300", "1,595", "1,633", "+2.4%"], ["400", "1,158", "1,182", "+2.0%"],
            ["Average", "", "", "+2.5%"],
        ]),
        ("diskann_r32 — C=32", [
            ["10", "12,137", "12,434", "+2.4%"], ["20", "12,008", "12,299", "+2.4%"],
            ["30", "11,245", "11,508", "+2.3%"], ["50", "8,726", "9,120", "+4.5%"],
            ["75", "7,754", "7,810", "+0.7%"], ["100", "6,472", "6,763", "+4.5%"],
            ["150", "5,119", "5,262", "+2.8%"], ["200", "3,851", "3,979", "+3.3%"],
            ["300", "2,515", "2,587", "+2.9%"], ["400", "1,776", "1,834", "+3.3%"],
            ["Average", "", "", "+2.9%"],
        ]),
        ("diskann_r64 — C=16", [
            ["10", "8,672", "8,951", "+3.2%"], ["20", "6,841", "7,054", "+3.1%"],
            ["30", "5,642", "5,787", "+2.6%"], ["50", "4,163", "4,255", "+2.2%"],
            ["75", "3,125", "3,170", "+1.5%"], ["100", "2,476", "2,516", "+1.6%"],
            ["150", "1,693", "1,725", "+1.9%"], ["200", "1,251", "1,269", "+1.4%"],
            ["300", "786", "801", "+1.8%"], ["400", "557", "565", "+1.4%"],
            ["Average", "", "", "+2.1%"],
        ]),
        ("diskann_r64 — C=32", [
            ["10", "11,296", "11,580", "+2.5%"], ["20", "9,448", "9,432", "-0.2%"],
            ["30", "8,008", "8,229", "+2.8%"], ["50", "6,501", "6,767", "+4.1%"],
            ["75", "5,218", "5,389", "+3.3%"], ["100", "3,984", "4,079", "+2.4%"],
            ["150", "2,664", "2,734", "+2.6%"], ["200", "1,902", "1,957", "+2.9%"],
            ["300", "1,167", "1,190", "+2.0%"], ["400", "803", "819", "+1.9%"],
            ["Average", "", "", "+2.4%"],
        ]),
    ]:
        h(doc, title_text, level=2)
        tbl(doc, ["L_is", "Base QPS", "Pre QPS", "Change"], rows_data)
        p(doc, "")

    doc.add_page_break()

    # CPU Profiling
    h(doc, "CPU Profiling — search_neighbor_list_realloc", level=1)
    p(doc, "The prealloc optimization targets the search_neighbor_list_realloc category, which measures time spent allocating/reallocating Vec storage for neighbor lists during search.", size=9)

    tbl(doc,
        ["Config", "Baseline", "Prealloc", "Reduction"],
        [
            ["diskann_r32_sv150", "0.94%", "0.68%", "-0.26pp"],
            ["diskann_r32_sv400", "0.81%", "0.61%", "-0.20pp"],
            ["diskann_r64_sv75", "0.53%", "0.48%", "-0.05pp"],
            ["diskann_r64_sv200", "0.66%", "0.40%", "-0.26pp"],
        ])

    # Full CPU breakdown — R32 SV150
    h(doc, "Full CPU Breakdown — diskann_r32_sv150", level=2)
    tbl(doc,
        ["Category", "Baseline", "Prealloc", "Δpp"],
        [
            ["EXTENSION", "70.8%", "70.8%", "-0.0"],
            ["CORE", "24.4%", "24.4%", "-0.1"],
            ["PG", "4.0%", "4.1%", "+0.0"],
            ["OTHER", "0.7%", "0.8%", "+0.1"],
        ])
    p(doc, "")
    tbl(doc,
        ["Extension Subcategory", "Baseline", "Prealloc", "Δpp"],
        [
            ["search_buffer_prefetch", "23.7%", "23.2%", "-0.4"],
            ["search_next_results", "18.1%", "18.6%", "+0.5"],
            ["search_buffer_read_data", "13.2%", "13.3%", "+0.1"],
            ["search_get_neighbors_logic", "7.1%", "7.3%", "+0.1"],
            ["search_buffer_release", "3.7%", "3.6%", "-0.2"],
            ["search_buffer_read_neighbors", "1.3%", "1.5%", "+0.2"],
            ["search_buffer_lwlock", "1.0%", "1.0%", "+0.0"],
            ["search_neighbor_list_realloc", "0.9%", "0.7%", "-0.3"],
            ["search_ffi_sigsetjmp", "0.7%", "0.6%", "-0.1"],
            ["search_ffi_thread_check", "0.3%", "0.3%", "+0.0"],
            ["pg_memctx_extension", "0.2%", "0.1%", "-0.1"],
            ["search_other_amgettuple", "0.1%", "0.2%", "+0.0"],
        ])

    # Full CPU breakdown — R64 SV200
    h(doc, "Full CPU Breakdown — diskann_r64_sv200", level=2)
    tbl(doc,
        ["Category", "Baseline", "Prealloc", "Δpp"],
        [
            ["EXTENSION", "64.2%", "62.1%", "-2.1"],
            ["CORE", "33.9%", "35.8%", "+1.9"],
            ["PG", "1.6%", "1.8%", "+0.2"],
            ["OTHER", "0.3%", "0.3%", "+0.0"],
        ])
    p(doc, "")
    tbl(doc,
        ["Extension Subcategory", "Baseline", "Prealloc", "Δpp"],
        [
            ["search_buffer_prefetch", "24.4%", "21.6%", "-2.8"],
            ["search_next_results", "15.7%", "17.0%", "+1.3"],
            ["search_buffer_read_data", "11.4%", "10.5%", "-0.9"],
            ["search_get_neighbors_logic", "6.0%", "6.3%", "+0.3"],
            ["search_buffer_release", "3.0%", "3.2%", "+0.2"],
            ["search_buffer_read_neighbors", "0.8%", "0.9%", "+0.1"],
            ["search_buffer_lwlock", "0.7%", "0.8%", "+0.0"],
            ["search_neighbor_list_realloc", "0.7%", "0.4%", "-0.3"],
            ["search_ffi_sigsetjmp", "0.5%", "0.5%", "-0.1"],
            ["search_ffi_thread_check", "0.3%", "0.3%", "-0.0"],
            ["search_other_amgettuple", "0.2%", "0.2%", "-0.0"],
            ["setup_other", "0.2%", "0.2%", "+0.0"],
            ["pg_memctx_extension", "0.1%", "0.2%", "+0.1"],
        ])

    doc.add_page_break()

    # Summary
    h(doc, "Summary")
    tbl(doc,
        ["Metric", "Change"],
        [
            ["Serial QPS (avg across all l_values, both indexes)", "+2.5%"],
            ["Concurrent QPS @ C=16 (avg)", "+2.3%"],
            ["Concurrent QPS @ C=32 (avg)", "+2.7%"],
            ["Build time (avg)", "-2.4%"],
            ["Index size", "No change"],
            ["Recall", "No change (within noise)"],
        ])
    p(doc, "")
    p(doc, (
        "The optimization shows a consistent +2.5% serial QPS and +2.3–2.7% concurrent QPS improvement "
        "on average across all configurations. The search_neighbor_list_realloc CPU category was reduced "
        "by ~0.2–0.3pp, confirming the optimization is working as intended."
    ), size=9)

    doc.save(OUT_PATH)
    print(f"Generated: {OUT_PATH}")
    print(f"Size: {os.path.getsize(OUT_PATH):,} bytes")


if __name__ == "__main__":
    build()
