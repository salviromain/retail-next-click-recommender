#!/usr/bin/env python3
"""Build the editable Word guide from its Markdown source (requires python-docx)."""

from pathlib import Path
import argparse
import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/project-guide.md"
TARGET = ROOT / "docs/product-recall-project-guide.docx"


def inline(paragraph, text):
    pattern = r"(\[[^\]]+\]\(https://[^)]+\)|\*\*[^*]+\*\*)"
    for part in re.split(pattern, text):
        match = re.fullmatch(r"\[([^\]]+)\]\((https://[^)]+)\)", part)
        if match:
            label, url = match.groups()
            link = OxmlElement("w:hyperlink")
            link.set(qn("r:id"), paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True))
            run = OxmlElement("w:r")
            props = OxmlElement("w:rPr")
            color = OxmlElement("w:color")
            color.set(qn("w:val"), "174A7E")
            props.append(color)
            underline = OxmlElement("w:u")
            underline.set(qn("w:val"), "single")
            props.append(underline)
            run.append(props)
            content = OxmlElement("w:t")
            content.text = label
            run.append(content)
            link.append(run)
            paragraph._p.append(link)
        elif part.startswith("**"):
            paragraph.add_run(part[2:-2]).bold = True
        else:
            paragraph.add_run(part)


def table(doc, rows):
    result = doc.add_table(rows=1, cols=len(rows[0]))
    result.alignment = WD_TABLE_ALIGNMENT.CENTER
    result.autofit = False
    numeric = "cost" in rows[0][1].lower() or "allocation" in rows[0][1].lower()
    widths = [4.7, 1.8] if numeric else [1.6, 4.9]
    for col, width in zip(result.columns, widths):
        col.width = Inches(width)
    for index, values in enumerate(rows):
        cells = result.rows[0].cells if index == 0 else result.add_row().cells
        for number, value in enumerate(values):
            cells[number].width = Inches(widths[number])
            cells[number].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cells[number].paragraphs[0]
            p.paragraph_format.space_after = Pt(4)
            p.paragraph_format.space_before = Pt(4)
            inline(p, value)
            if numeric and number == 1:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            props = cells[number]._tc.get_or_add_tcPr()
            borders = OxmlElement("w:tcBorders")
            for side in ("top", "left", "bottom", "right"):
                border = OxmlElement(f"w:{side}")
                for name, setting in (("val", "single"), ("sz", "4"), ("color", "D9D9D9")):
                    border.set(qn(f"w:{name}"), setting)
                borders.append(border)
            props.append(borders)
            if index == 0:
                shade = OxmlElement("w:shd")
                shade.set(qn("w:fill"), "E7E6E6")
                props.append(shade)
                for run in p.runs:
                    run.bold = True
        cant_split = OxmlElement("w:cantSplit")
        result.rows[index]._tr.get_or_add_trPr().append(cant_split)
    repeat = OxmlElement("w:tblHeader")
    result.rows[0]._tr.get_or_add_trPr().append(repeat)


def restart_numbering(doc):
    numbering = doc.part.numbering_part.element
    style_id = doc.styles["List Number"].element.pPr.numPr.numId.val
    original = numbering.xpath(f'./w:num[@w:numId="{style_id}"]')[0]
    abstract_id = original.find(qn("w:abstractNumId")).get(qn("w:val"))
    number_id = max(int(num.get(qn("w:numId"))) for num in numbering.findall(qn("w:num"))) + 1
    definition = OxmlElement("w:num")
    definition.set(qn("w:numId"), str(number_id))
    abstract = OxmlElement("w:abstractNumId")
    abstract.set(qn("w:val"), abstract_id)
    definition.append(abstract)
    override = OxmlElement("w:lvlOverride")
    override.set(qn("w:ilvl"), "0")
    start = OxmlElement("w:startOverride")
    start.set(qn("w:val"), "1")
    override.append(start)
    definition.append(override)
    numbering.append(definition)
    return number_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path, default=TARGET)
    args = parser.parse_args()
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.top_margin = section.bottom_margin = Inches(1)
    section.left_margin = section.right_margin = Inches(1)
    for name in ("Normal", "Title", "Heading 1", "Heading 2", "Footer", "List Bullet", "List Number"):
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style.font.color.rgb = RGBColor(0, 0, 0)
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for key in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn("w:" + key), None)
        style.font.size = Pt(12)
    normal = doc.styles["Normal"].paragraph_format
    normal.line_spacing = 1.1
    normal.space_before, normal.space_after = Pt(0), Pt(6)
    doc.styles["Title"].font.size = Pt(18)
    for border in doc.styles["Title"].element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.set(qn("w:val"), "nil")
    heading = doc.styles["Heading 1"]
    heading.font.size = Pt(15)
    heading.paragraph_format.space_before = Pt(12)
    heading.paragraph_format.space_after = Pt(6)
    heading.paragraph_format.keep_with_next = True
    subheading = doc.styles["Heading 2"]
    subheading.font.size = Pt(13)
    subheading.paragraph_format.space_before = Pt(9)
    subheading.paragraph_format.space_after = Pt(6)
    subheading.paragraph_format.keep_with_next = True
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    lines = args.source.read_text().splitlines()
    index = 0
    list_number_id = None
    while index < len(lines):
        line = lines[index].strip()
        index += 1
        if not line:
            continue
        if not re.match(r"^\d+\. ", line):
            list_number_id = None
        if line == "<!-- pagebreak -->":
            doc.add_page_break()
        elif line.startswith("# "):
            inline(doc.add_paragraph(style="Title"), line[2:])
        elif line.startswith("## "):
            inline(doc.add_paragraph(style="Heading 1"), line[3:])
        elif line.startswith("### "):
            inline(doc.add_paragraph(style="Heading 2"), line[4:])
        elif line.startswith("- "):
            inline(doc.add_paragraph(style="List Bullet"), line[2:])
        elif re.match(r"^\d+\. ", line):
            if list_number_id is None:
                list_number_id = restart_numbering(doc)
            paragraph = doc.add_paragraph(style="List Number")
            numbering = paragraph._p.get_or_add_pPr().get_or_add_numPr()
            numbering.get_or_add_ilvl().val = 0
            numbering.get_or_add_numId().val = list_number_id
            inline(paragraph, re.sub(r"^\d+\. ", "", line))
        elif line.startswith("|"):
            rows = [[part.strip() for part in line.strip("|").split("|")]]
            while index < len(lines) and lines[index].strip().startswith("|"):
                current = lines[index].strip()
                index += 1
                if not re.fullmatch(r"[|\s:\-]+", current):
                    rows.append([part.strip() for part in current.strip("|").split("|")])
            table(doc, rows)
        else:
            inline(doc.add_paragraph(), line)
    doc.core_properties.title = next((line[2:] for line in lines if line.startswith("# ")), "Project guide")
    doc.core_properties.subject = "Project workflow, objectives, evaluation and deliverables"
    doc.core_properties.author = "Product recall forecasting project"
    doc.save(args.output)
    print(args.output)


if __name__ == "__main__":
    main()
