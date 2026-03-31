#!/usr/bin/env python3
"""Convert performance_summary.md to a Word document with embedded plot images."""

import os
import re
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MD_FILE = os.path.join(SCRIPT_DIR, "performance_summary.md")
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "performance_summary.docx")


def set_cell_shading(cell, color_hex):
    """Set background shading for a table cell."""
    shading = cell._element.get_or_add_tcPr()
    shd = shading.makeelement(qn("w:shd"), {
        qn("w:fill"): color_hex,
        qn("w:val"): "clear",
    })
    shading.append(shd)


def style_table(table):
    """Apply professional styling to a table."""
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    # Style header row
    if table.rows:
        for cell in table.rows[0].cells:
            set_cell_shading(cell, "2B579A")
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in paragraph.runs:
                    run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                    run.font.bold = True
                    run.font.size = Pt(9)
    # Style data rows
    for i, row in enumerate(table.rows[1:], 1):
        bg = "F2F2F2" if i % 2 == 0 else "FFFFFF"
        for cell in row.cells:
            set_cell_shading(cell, bg)
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in paragraph.runs:
                    run.font.size = Pt(9)


def add_formatted_text(paragraph, text):
    """Parse inline markdown formatting (**bold**, `code`) and add runs."""
    # Split on bold and code markers
    parts = re.split(r'(\*\*.*?\*\*|`.*?`)', text)
    for part in parts:
        if part.startswith('**') and part.endswith('**'):
            run = paragraph.add_run(part[2:-2])
            run.bold = True
        elif part.startswith('`') and part.endswith('`'):
            run = paragraph.add_run(part[1:-1])
            run.font.name = 'Courier New'
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(0xC0, 0x39, 0x2B)
        else:
            paragraph.add_run(part)


def parse_table(lines):
    """Parse markdown table lines into header + rows."""
    rows = []
    for line in lines:
        line = line.strip()
        if line.startswith('|') and not re.match(r'^\|[\s\-:|]+\|$', line):
            cells = [c.strip() for c in line.split('|')[1:-1]]
            rows.append(cells)
    return rows


def convert_md_to_docx(md_path, output_path):
    doc = Document()

    # Set default font
    style = doc.styles['Normal']
    font = style.font
    font.name = 'Calibri'
    font.size = Pt(11)

    # Configure heading styles
    for level in range(1, 4):
        h_style = doc.styles[f'Heading {level}']
        h_style.font.color.rgb = RGBColor(0x1F, 0x49, 0x7D)

    with open(md_path, 'r') as f:
        content = f.read()

    lines = content.split('\n')
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Skip empty lines
        if not stripped:
            i += 1
            continue

        # Horizontal rule
        if stripped == '---':
            # Add a thin line
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(6)
            run = p.add_run('─' * 80)
            run.font.color.rgb = RGBColor(0xCC, 0xCC, 0xCC)
            run.font.size = Pt(6)
            i += 1
            continue

        # Images - resolve path relative to the markdown file's directory
        img_match = re.match(r'^!\[(.*?)\]\((.*?)\)$', stripped)
        if img_match:
            alt_text = img_match.group(1)
            img_path = img_match.group(2)
            full_img_path = os.path.join(SCRIPT_DIR, img_path)
            if os.path.exists(full_img_path):
                # Add caption above
                cap = doc.add_paragraph()
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = cap.add_run(f"Figure: {alt_text}")
                run.italic = True
                run.font.size = Pt(10)
                run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
                # Add image
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = p.add_run()
                run.add_picture(full_img_path, width=Inches(5.8))
                # Small space after
                p.paragraph_format.space_after = Pt(8)
            else:
                p = doc.add_paragraph()
                run = p.add_run(f"[Image not found: {img_path}]")
                run.italic = True
                run.font.color.rgb = RGBColor(0xFF, 0x00, 0x00)
            i += 1
            continue

        # Headings
        heading_match = re.match(r'^(#{1,4})\s+(.*)', stripped)
        if heading_match:
            level = len(heading_match.group(1))
            text = heading_match.group(2)
            heading = doc.add_heading(level=min(level, 3))
            add_formatted_text(heading, text)
            i += 1
            continue

        # Table detection
        if stripped.startswith('|') and i + 1 < len(lines):
            table_lines = []
            j = i
            while j < len(lines) and lines[j].strip().startswith('|'):
                table_lines.append(lines[j])
                j += 1
            if len(table_lines) >= 2:
                rows = parse_table(table_lines)
                if rows and len(rows) >= 1:
                    num_cols = len(rows[0])
                    tbl = doc.add_table(rows=len(rows), cols=num_cols)
                    tbl.style = 'Table Grid'
                    for r_idx, row_data in enumerate(rows):
                        for c_idx, cell_text in enumerate(row_data):
                            if c_idx < num_cols:
                                cell = tbl.cell(r_idx, c_idx)
                                cell.text = ''
                                p = cell.paragraphs[0]
                                # Strip markdown bold for clean display
                                clean = cell_text.replace('**', '')
                                p.add_run(clean)
                                if '**' in cell_text:
                                    for run in p.runs:
                                        run.bold = True
                    style_table(tbl)
                    # Add spacing after table
                    doc.add_paragraph()
            i = j
            continue

        # Bullet points
        if stripped.startswith('- '):
            text = stripped[2:]
            p = doc.add_paragraph(style='List Bullet')
            add_formatted_text(p, text)
            i += 1
            continue

        # Block quote
        if stripped.startswith('> '):
            text = stripped[2:]
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.5)
            run = p.add_run(text)
            run.italic = True
            run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
            i += 1
            continue

        # Regular paragraph
        p = doc.add_paragraph()
        add_formatted_text(p, stripped)
        i += 1

    doc.save(output_path)
    print(f"Word document saved to: {output_path}")


if __name__ == '__main__':
    convert_md_to_docx(MD_FILE, OUTPUT_FILE)
