import html
import io
import json
import re
import textwrap
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
import os

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image as PdfImage,
    ListFlowable,
    ListItem,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table as PdfTable,
    TableStyle,
)


Block = Tuple[str, Any]
_LOCAL_URL = re.compile(
    r"(?i)\b(?:https?://)?(?:localhost|127\.0\.0\.1|0\.0\.0\.0)"
    r"(?::\d+)?(?:/[^\s<>()]*)?"
)
_WINDOWS_PATH = re.compile(r"(?i)\b[a-z]:\\(?:[^\s<>\"']+)")
_INTERNAL_PATH = re.compile(
    r"(?i)(?<![\w])/(?:api|docs|openapi|backend|frontend|app|data|uploads|"
    r"venv|database|logs?)/[^\s<>()]*"
)
_INTERNAL_LABEL = re.compile(
    r"(?i)^\s*(?:api endpoint|localhost|debug(?:ging)?(?: information)?|"
    r"internal (?:application )?(?:path|processing|log|metadata)|"
    r"development environment|database (?:information|details)|"
    r"processing logs?)\s*[:=-]"
)
_TABLE_SEPARATOR = re.compile(r"^\s*\|?[\s:|-]+\|?\s*$")


def clean_export_text(value: Optional[str]) -> str:
    """Remove local application/debug details while preserving lecture content."""
    if not value:
        return ""
    cleaned_lines = []
    for line in str(value).splitlines():
        if _INTERNAL_LABEL.search(line):
            continue
        line = _LOCAL_URL.sub("", line)
        line = _WINDOWS_PATH.sub("", line)
        line = _INTERNAL_PATH.sub("", line)
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines).strip()


def safe_filename(title: str, extension: str) -> str:
    stem = clean_export_text(title)
    stem = re.sub(r"[^A-Za-z0-9 _-]+", "", stem)
    stem = re.sub(r"[\s_-]+", "-", stem).strip("-")[:70]
    return f"{stem or 'study-notes'}.{extension}"


def _inline_markup(value: str) -> str:
    escaped = html.escape(value, quote=False)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<i>\1</i>", escaped)
    escaped = re.sub(
        r"`([^`]+)`",
        r'<font name="NotesCode" color="#334155" backColor="#F1F5F9">\1</font>',
        escaped,
    )
    return escaped


def _table_cells(line: str) -> List[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def parse_markdown(text: Optional[str]) -> List[Block]:
    lines = clean_export_text(text).splitlines()
    blocks: List[Block] = []
    paragraph_lines: List[str] = []

    def flush_paragraph() -> None:
        if paragraph_lines:
            blocks.append(("paragraph", " ".join(line.strip() for line in paragraph_lines)))
            paragraph_lines.clear()

    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped:
            flush_paragraph()
            index += 1
            continue
        if stripped.startswith("```"):
            flush_paragraph()
            index += 1
            code_lines = []
            while index < len(lines) and not lines[index].strip().startswith("```"):
                code_lines.append(lines[index])
                index += 1
            blocks.append(("code", "\n".join(code_lines)))
            index += 1
            continue
        if "|" in stripped and index + 1 < len(lines) and _TABLE_SEPARATOR.match(lines[index + 1]):
            flush_paragraph()
            headers = _table_cells(stripped)
            rows = []
            index += 2
            while index < len(lines) and "|" in lines[index]:
                rows.append(_table_cells(lines[index]))
                index += 1
            blocks.append(("table", [headers] + rows))
            continue
        heading = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if heading:
            flush_paragraph()
            blocks.append(("heading", (len(heading.group(1)), heading.group(2).strip())))
            index += 1
            continue
        bullet = re.match(r"^(?:[-*•])\s+(.+)$", stripped)
        if bullet:
            flush_paragraph()
            items = []
            while index < len(lines):
                current = re.match(r"^\s*(?:[-*•])\s+(.+)$", lines[index])
                if not current:
                    break
                items.append(current.group(1).strip())
                index += 1
            blocks.append(("bullet_list", items))
            continue
        numbered = re.match(r"^\d+[.)]\s+(.+)$", stripped)
        if numbered:
            flush_paragraph()
            items = []
            while index < len(lines):
                current = re.match(r"^\s*\d+[.)]\s+(.+)$", lines[index])
                if not current:
                    break
                items.append(current.group(1).strip())
                index += 1
            blocks.append(("numbered_list", items))
            continue
        paragraph_lines.append(stripped)
        index += 1
    flush_paragraph()
    return blocks


def _note_description_blocks(note: Any) -> List[Block]:
    blocks = parse_markdown(getattr(note, "description", ""))
    raw_items = getattr(note, "items_json", None)
    if isinstance(raw_items, str):
        try:
            raw_items = json.loads(raw_items)
        except ValueError:
            raw_items = None
    if isinstance(raw_items, dict):
        items = [
            f"**{clean_export_text(str(key))}:** {clean_export_text(str(value))}"
            for key, value in raw_items.items()
        ]
    elif isinstance(raw_items, list):
        items = []
        for item in raw_items:
            if isinstance(item, str):
                items.append(clean_export_text(item))
            elif isinstance(item, dict):
                label = clean_export_text(str(
                    item.get("title") or item.get("term") or item.get("label") or ""
                ))
                detail = clean_export_text(str(
                    item.get("description") or item.get("text") or item.get("content") or ""
                ))
                if label and detail:
                    items.append(f"**{label}:** {detail}")
                elif label or detail:
                    items.append(str(label or detail))
    else:
        items = []
    items = [item for item in items if item.strip()]
    if items:
        blocks.extend([("heading", (2, "Additional Key Points")), ("bullet_list", items)])
    return blocks


def _wrap_code(value: str, width: int = 94) -> str:
    wrapped = []
    for line in value.expandtabs(4).splitlines():
        if not line:
            wrapped.append("")
            continue
        indent = len(line) - len(line.lstrip())
        wrapped.extend(
            textwrap.wrap(
                line,
                width=max(width, indent + 12),
                subsequent_indent=" " * min(indent + 4, 20),
                break_long_words=True,
                break_on_hyphens=False,
                replace_whitespace=False,
                drop_whitespace=False,
            )
            or [""]
        )
    return "\n".join(wrapped)


def _pdf_styles():
    if "NotesSans" not in pdfmetrics.getRegisteredFontNames():
        font_dir = Path(reportlab.__file__).resolve().parent / "fonts"
        windows_font_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        sans_regular = windows_font_dir / "segoeui.ttf"
        sans_bold = windows_font_dir / "segoeuib.ttf"
        sans_italic = windows_font_dir / "segoeuii.ttf"
        sans_bold_italic = windows_font_dir / "segoeuiz.ttf"
        if not all(path.is_file() for path in (sans_regular, sans_bold, sans_italic, sans_bold_italic)):
            sans_regular = font_dir / "Vera.ttf"
            sans_bold = font_dir / "VeraBd.ttf"
            sans_italic = font_dir / "VeraIt.ttf"
            sans_bold_italic = font_dir / "VeraBI.ttf"

        code_regular = windows_font_dir / "consola.ttf"
        code_bold = windows_font_dir / "consolab.ttf"
        if not code_regular.is_file():
            code_regular = font_dir / "Vera.ttf"
        if not code_bold.is_file():
            code_bold = code_regular

        pdfmetrics.registerFont(TTFont("NotesSans", str(sans_regular)))
        pdfmetrics.registerFont(TTFont("NotesSans-Bold", str(sans_bold)))
        pdfmetrics.registerFont(TTFont("NotesSans-Italic", str(sans_italic)))
        pdfmetrics.registerFont(TTFont("NotesSans-BoldItalic", str(sans_bold_italic)))
        pdfmetrics.registerFont(TTFont("NotesCode", str(code_regular)))
        pdfmetrics.registerFont(TTFont("NotesCode-Bold", str(code_bold)))
        pdfmetrics.registerFontFamily(
            "NotesSans",
            normal="NotesSans",
            bold="NotesSans-Bold",
            italic="NotesSans-Italic",
            boldItalic="NotesSans-BoldItalic",
        )
        pdfmetrics.registerFontFamily(
            "NotesCode",
            normal="NotesCode",
            bold="NotesCode-Bold",
            italic="NotesCode",
            boldItalic="NotesCode-Bold",
        )
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "NotesTitle",
            parent=base["Title"],
            fontName="NotesSans-Bold",
            fontSize=20,
            leading=25,
            textColor=colors.HexColor("#17365D"),
            alignment=TA_CENTER,
            spaceAfter=20,
        ),
        "section": ParagraphStyle(
            "NotesSection",
            parent=base["Heading2"],
            fontName="NotesSans-Bold",
            fontSize=14,
            leading=18,
            textColor=colors.HexColor("#1F4E79"),
            spaceBefore=13,
            spaceAfter=7,
            keepWithNext=True,
        ),
        "subheading": ParagraphStyle(
            "NotesSubheading",
            parent=base["Heading3"],
            fontName="NotesSans-Bold",
            fontSize=11,
            leading=14,
            textColor=colors.HexColor("#365F91"),
            spaceBefore=8,
            spaceAfter=4,
            keepWithNext=True,
        ),
        "paragraph": ParagraphStyle(
            "NotesParagraph",
            parent=base["BodyText"],
            fontName="NotesSans",
            fontSize=9.5,
            leading=14,
            textColor=colors.HexColor("#243247"),
            spaceAfter=6,
            splitLongWords=True,
        ),
        "table": ParagraphStyle(
            "NotesTable",
            parent=base["BodyText"],
            fontName="NotesSans",
            fontSize=8.5,
            leading=11,
            textColor=colors.HexColor("#243247"),
        ),
        "code": ParagraphStyle(
            "NotesCode",
            parent=base["Code"],
            fontName="NotesCode",
            fontSize=7.5,
            leading=10,
            textColor=colors.HexColor("#172033"),
            backColor=colors.HexColor("#F3F6FA"),
            borderColor=colors.HexColor("#CBD5E1"),
            borderWidth=0.5,
            borderPadding=7,
            spaceBefore=4,
            spaceAfter=8,
            splitLongWords=True,
        ),
    }


def _append_pdf_blocks(story: List[Any], blocks: Sequence[Block], styles: Dict[str, Any]) -> None:
    for kind, value in blocks:
        if kind == "heading":
            level, text = value
            style = styles["subheading"] if level > 1 else styles["section"]
            story.append(Paragraph(_inline_markup(text), style))
        elif kind == "paragraph":
            story.append(Paragraph(_inline_markup(value), styles["paragraph"]))
        elif kind in {"bullet_list", "numbered_list"}:
            items = [
                ListItem(Paragraph(_inline_markup(item), styles["paragraph"]), leftIndent=12)
                for item in value
            ]
            story.append(
                ListFlowable(
                    items,
                    bulletType="bullet" if kind == "bullet_list" else "1",
                    leftIndent=18,
                    bulletFontName="NotesSans",
                    bulletFontSize=8,
                    spaceAfter=6,
                )
            )
        elif kind == "code":
            story.append(Preformatted(_wrap_code(value), styles["code"], maxLineLength=94))
        elif kind == "table":
            column_count = max(len(row) for row in value)
            cell_rows = []
            for row in value:
                padded = row + [""] * (column_count - len(row))
                cell_rows.append([
                    Paragraph(_inline_markup(cell), styles["table"])
                    for cell in padded
                ])
            content_lengths = [
                max(
                    len(str(row[column_index]))
                    for row in value
                    if column_index < len(row)
                )
                for column_index in range(column_count)
            ]
            total_length = sum(content_lengths) or column_count
            available_width = 7.0 * inch
            col_widths = [
                max(
                    available_width * 0.16,
                    available_width * (length / total_length),
                )
                for length in content_lengths
            ]
            width_overflow = sum(col_widths) - available_width
            if width_overflow > 0:
                shrinkable = sum(
                    max(0, width - available_width * 0.16)
                    for width in col_widths
                )
                if shrinkable:
                    col_widths = [
                        width - width_overflow * max(0, width - available_width * 0.16) / shrinkable
                        for width in col_widths
                    ]
            table = PdfTable(
                cell_rows,
                colWidths=col_widths,
                repeatRows=1,
                splitByRow=1,
                hAlign="LEFT",
            )
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF6")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#17365D")),
                ("FONTNAME", (0, 0), (-1, 0), "NotesSans-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]))
            for row_index in range(len(cell_rows)):
                table.setStyle(TableStyle([
                    ("NOSPLIT", (0, row_index), (-1, row_index)),
                ]))
            story.extend([table, Spacer(1, 8)])


def _pdf_page_number(canvas, document) -> None:
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#D7DEE8"))
    canvas.setLineWidth(0.5)
    canvas.line(0.75 * inch, 0.58 * inch, 7.75 * inch, 0.58 * inch)
    canvas.setFont("NotesSans", 8)
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.drawCentredString(letter[0] / 2, 0.38 * inch, str(document.page))
    canvas.restoreState()


def build_pdf(
    title: str,
    notes: Iterable[Any],
    frame_paths: Optional[Dict[int, str]] = None,
) -> bytes:
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.75 * inch,
        leftMargin=0.75 * inch,
        topMargin=0.72 * inch,
        bottomMargin=0.78 * inch,
        pageCompression=0,
        title=clean_export_text(title) or "Study Notes",
        author="",
    )
    styles = _pdf_styles()
    story: List[Any] = [
        Paragraph(_inline_markup(clean_export_text(title) or "Study Notes"), styles["title"])
    ]
    for note in notes:
        note_title = clean_export_text(getattr(note, "title", "")) or "Study Notes"
        story.append(Paragraph(_inline_markup(note_title), styles["section"]))
        _append_pdf_blocks(story, _note_description_blocks(note), styles)
        code = clean_export_text(getattr(note, "code_snippet", None))
        if code:
            story.append(Preformatted(_wrap_code(code), styles["code"], maxLineLength=94))
        explanation = clean_export_text(getattr(note, "code_explanation", None))
        if explanation:
            story.append(Paragraph("Code explanation", styles["subheading"]))
            _append_pdf_blocks(story, parse_markdown(explanation), styles)

        frame_id = getattr(note, "frame_id", None)
        frame_path = (frame_paths or {}).get(frame_id)
        if frame_path and Path(frame_path).is_file():
            image = PdfImage(
                frame_path,
                width=7.0 * inch,
                height=4.5 * inch,
                kind="bound",
                hAlign="CENTER",
            )
            story.extend([Spacer(1, 4), image, Spacer(1, 8)])

    document.build(story, onFirstPage=_pdf_page_number, onLaterPages=_pdf_page_number)
    return buffer.getvalue()


def _set_cell_shading(cell, fill: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    properties.append(shading)


def _add_word_page_number(document: Document) -> None:
    paragraph = document.sections[0].footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = " PAGE "
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instruction, end])


def _shade_word_run(run, fill: str) -> None:
    properties = run._r.get_or_add_rPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    properties.append(shading)


def _style_word_code_paragraph(paragraph) -> None:
    properties = paragraph._p.get_or_add_pPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), "F8FAFC")
    properties.append(shading)
    borders = OxmlElement("w:pBdr")
    for edge in ("top", "left", "bottom", "right"):
        border = OxmlElement(f"w:{edge}")
        border.set(qn("w:val"), "single")
        border.set(qn("w:sz"), "4")
        border.set(qn("w:color"), "DBE3EC")
        borders.append(border)
    properties.append(borders)
    spacing = OxmlElement("w:spacing")
    spacing.set(qn("w:before"), "120")
    spacing.set(qn("w:after"), "120")
    properties.append(spacing)


def _add_word_inline(paragraph, text: str) -> None:
    parts = re.split(r"(\*\*.*?\*\*|`[^`]*`|\*[^*]+\*)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            paragraph.add_run(part[2:-2]).bold = True
        elif part.startswith("`") and part.endswith("`"):
            run = paragraph.add_run(part[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(51, 65, 85)
            _shade_word_run(run, "F1F5F9")
        elif part.startswith("*") and part.endswith("*"):
            paragraph.add_run(part[1:-1]).italic = True
        else:
            paragraph.add_run(part)


def _add_word_blocks(document: Document, blocks: Sequence[Block]) -> None:
    for kind, value in blocks:
        if kind == "heading":
            level, text = value
            paragraph = document.add_paragraph(style="Heading 3" if level > 1 else "Heading 2")
            paragraph.paragraph_format.keep_with_next = True
            _add_word_inline(paragraph, text)
        elif kind == "paragraph":
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.space_after = Pt(6)
            _add_word_inline(paragraph, value)
        elif kind in {"bullet_list", "numbered_list"}:
            style = "List Bullet" if kind == "bullet_list" else "List Number"
            for item in value:
                paragraph = document.add_paragraph(style=style)
                paragraph.paragraph_format.space_after = Pt(2)
                _add_word_inline(paragraph, item)
        elif kind == "code":
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.left_indent = Inches(0.15)
            paragraph.paragraph_format.right_indent = Inches(0.1)
            paragraph.paragraph_format.space_before = Pt(4)
            paragraph.paragraph_format.space_after = Pt(8)
            _style_word_code_paragraph(paragraph)
            for line_index, line in enumerate(_wrap_code(value, width=88).splitlines()):
                if line_index:
                    paragraph.add_run().add_break()
                run = paragraph.add_run(line)
                run.font.name = "Consolas"
                run.font.size = Pt(8)
                run.font.color.rgb = RGBColor(31, 41, 55)
        elif kind == "table":
            column_count = max(len(row) for row in value)
            table = document.add_table(rows=0, cols=column_count)
            table.style = "Light Shading Accent 1"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            table.autofit = False
            table_properties = table._tbl.tblPr
            layout = table_properties.find(qn("w:tblLayout"))
            if layout is None:
                layout = OxmlElement("w:tblLayout")
                table_properties.append(layout)
            layout.set(qn("w:type"), "fixed")
            content_lengths = [
                max(
                    len(str(row[column_index]))
                    for row in value
                    if column_index < len(row)
                )
                for column_index in range(column_count)
            ]
            total_length = sum(content_lengths) or column_count
            table_width = 6.9
            for column_index, length in enumerate(content_lengths):
                width = Inches(table_width * max(0.16, length / total_length))
                table.columns[column_index].width = width
            for row_index, row in enumerate(value):
                cells = table.add_row().cells
                row_properties = table.rows[row_index]._tr.get_or_add_trPr()
                row_properties.append(OxmlElement("w:cantSplit"))
                for column_index, cell_value in enumerate(row):
                    cell = cells[column_index]
                    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    cell.width = table.columns[column_index].width
                    cell.text = ""
                    _add_word_inline(cell.paragraphs[0], cell_value)
                    if row_index == 0:
                        _set_cell_shading(cell, "E8EEF6")
                        for run in cell.paragraphs[0].runs:
                            run.bold = True
            header_properties = table.rows[0]._tr.get_or_add_trPr()
            header_repeat = OxmlElement("w:tblHeader")
            header_repeat.set(qn("w:val"), "true")
            header_properties.append(header_repeat)
            document.add_paragraph()


def _add_word_image(document: Document, image_path: str) -> None:
    try:
        from PIL import Image

        with Image.open(image_path) as image:
            width, height = image.size
        if width <= 0 or height <= 0:
            return
        aspect = width / height
        if aspect >= 6.5 / 4.5:
            document.add_picture(image_path, width=Inches(6.5))
        else:
            document.add_picture(image_path, height=Inches(4.5))
        document.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    except (OSError, ValueError):
        raise


def build_docx(
    title: str,
    notes: Iterable[Any],
    frame_paths: Optional[Dict[int, str]] = None,
) -> bytes:
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.8)

    normal = document.styles["Normal"]
    normal.font.name = "Aptos"
    normal.font.size = Pt(10)
    normal.font.color.rgb = RGBColor(36, 50, 71)
    for style_name, size in (("Heading 1", 20), ("Heading 2", 14), ("Heading 3", 11)):
        style = document.styles[style_name]
        style.font.name = "Aptos Display"
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor(31, 78, 121)

    title_paragraph = document.add_paragraph()
    title_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_paragraph.paragraph_format.space_after = Pt(20)
    title_run = title_paragraph.add_run(clean_export_text(title) or "Study Notes")
    title_run.bold = True
    title_run.font.name = "Aptos Display"
    title_run.font.size = Pt(20)
    title_run.font.color.rgb = RGBColor(23, 54, 93)

    for note in notes:
        heading = document.add_paragraph(style="Heading 1")
        heading.paragraph_format.keep_with_next = True
        heading.add_run(clean_export_text(getattr(note, "title", "")) or "Study Notes")
        _add_word_blocks(document, _note_description_blocks(note))
        code = clean_export_text(getattr(note, "code_snippet", None))
        if code:
            _add_word_blocks(document, [("code", code)])
        explanation = clean_export_text(getattr(note, "code_explanation", None))
        if explanation:
            subheading = document.add_paragraph("Code explanation", style="Heading 2")
            subheading.paragraph_format.keep_with_next = True
            _add_word_blocks(document, parse_markdown(explanation))

        frame_id = getattr(note, "frame_id", None)
        frame_path = (frame_paths or {}).get(frame_id)
        if frame_path and Path(frame_path).is_file():
            _add_word_image(document, frame_path)
            document.add_paragraph()

    properties = document.core_properties
    properties.title = clean_export_text(title) or "Study Notes"
    properties.author = ""
    properties.last_modified_by = ""
    properties.subject = ""
    properties.comments = ""
    properties.keywords = ""

    _add_word_page_number(document)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
