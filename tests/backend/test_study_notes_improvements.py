import re
import sys
import zipfile
import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from docx import Document
from PIL import Image, ImageDraw, ImageFilter

backend_path = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_path))

from app.services.study_frame_filter import select_educational_frames
from app.services.study_notes_export import (
    build_docx,
    build_pdf,
    parse_markdown,
    _inline_markup,
)
from app.services.ai_service import CloudAIService


def _note(description, **values):
    fields = {
        "title": "Core Concepts",
        "description": description,
        "code_snippet": None,
        "code_explanation": None,
        "frame_id": None,
    }
    fields.update(values)
    return SimpleNamespace(**fields)


def _pdf_page_count(pdf_bytes):
    return len(re.findall(rb"/Type\s*/Page\b", pdf_bytes))


def test_frame_filter_rejects_talking_head_and_generic_fallback():
    frames = [
        {
            "id": 1,
            "timestamp": 1,
            "visual_description": "A teacher speaking to the camera.",
            "ocr_text": "Today we are discussing the upcoming exam.",
        },
        {
            "id": 2,
            "timestamp": 2,
            "visual_description": "Lecture slide demonstrating concepts related to this topic.",
            "ocr_text": "",
        },
        {
            "id": 3,
            "timestamp": 3,
            "visual_description": "An empty slide with a decorative background.",
            "ocr_text": "",
        },
    ]

    assert select_educational_frames(frames) == []


def test_whiteboard_heading_is_rejected_but_real_flowchart_is_kept():
    frames = [
        {
            "id": 20,
            "timestamp": 20,
            "visual_description": (
                "A teacher stands in front of a whiteboard. "
                "The only handwritten text is Introduction to Python."
            ),
            "ocr_text": "Introduction to Python",
        },
        {
            "id": 21,
            "timestamp": 21,
            "visual_description": (
                "A teacher stands beside an actual Python process flowchart "
                "showing decision branches and function calls."
            ),
            "ocr_text": "Start -> Input value -> if valid -> process -> Output",
        },
    ]

    selected = select_educational_frames(frames)

    assert [frame["id"] for frame in selected] == [21]


def test_frame_filter_keeps_educational_slide_with_teacher_and_deduplicates():
    description = "A teacher points to a neural network architecture diagram."
    ocr = "Input layer Hidden layer Output layer weights and activation"
    frames = [
        {"id": 1, "timestamp": 1, "visual_description": description, "ocr_text": ocr},
        {
            "id": 2,
            "timestamp": 2,
            "visual_description": description,
            "ocr_text": ocr,
        },
        {
            "id": 3,
            "timestamp": 3,
            "visual_description": "A blurred transition screen.",
            "ocr_text": "",
        },
    ]

    selected = select_educational_frames(frames)

    assert [frame["id"] for frame in selected] == [1]


def test_frame_filter_rejects_blurry_diagram_but_keeps_clear_one(tmp_path):
    sharp_path = tmp_path / "sharp.png"
    blurred_path = tmp_path / "blurred.png"
    image = Image.new("RGB", (640, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((100, 60, 250, 130), outline="black", width=4)
    draw.rectangle((380, 60, 530, 130), outline="black", width=4)
    draw.line((250, 95, 380, 95), fill="black", width=4)
    image.save(sharp_path)
    image.filter(ImageFilter.GaussianBlur(8)).save(blurred_path)
    frames = [
        {
            "id": 1,
            "timestamp": 1,
            "visual_description": "A flowchart showing two stages.",
            "ocr_text": "",
            "file_path": str(sharp_path),
        },
        {
            "id": 2,
            "timestamp": 2,
            "visual_description": "A flowchart showing two stages.",
            "ocr_text": "",
            "file_path": str(blurred_path),
        },
    ]

    assert [frame["id"] for frame in select_educational_frames(frames)] == [1]


def test_notes_generation_still_uses_selected_frame_evidence(monkeypatch):
    service = CloudAIService()
    frame = {
        "id": 12,
        "timestamp": 10,
        "visual_description": "A neural network architecture diagram.",
        "ocr_text": "Input layer Hidden layer Output layer and activation",
    }
    selected_frames = select_educational_frames([frame])
    response = json.dumps([{
        "title": "Network Architecture",
        "section_key": "diagrams",
        "description": "The diagram shows the flow between network layers.",
        "frame_id": 12,
    }])
    captured_prompt = {}

    monkeypatch.setattr(service, "_get_groq_client", lambda: object())

    def generate(prompt, operation, response_validator=None, **kwargs):
        captured_prompt["value"] = prompt
        assert operation == "Study notes"
        assert response_validator(response)
        return response

    monkeypatch.setattr(service, "_generate_json_response", generate)
    notes = service.generate_study_notes(
        [{"text": "A neural network uses connected layers to transform input."}],
        "Neural Networks",
        selected_frames,
    )

    assert notes[0]["frame_id"] == 12
    assert "Input layer Hidden layer" in captured_prompt["value"]


def test_markdown_comparison_is_parsed_as_a_real_table():
    blocks = parse_markdown(
        "### Comparison\n"
        "| Concept | Advantages | Disadvantages |\n"
        "| --- | --- | --- |\n"
        "| Stack | Last-in-first-out | Limited access |\n"
        "| Queue | Ordered processing | Extra overhead |\n"
    )

    table_blocks = [block for kind, block in blocks if kind == "table"]

    assert len(table_blocks) == 1
    assert table_blocks[0][0] == ["Concept", "Advantages", "Disadvantages"]
    assert table_blocks[0][1] == ["Stack", "Last-in-first-out", "Limited access"]


def test_short_and_long_pdf_exports_paginate_and_include_images(tmp_path):
    image_path = tmp_path / "diagram.png"
    Image.new("RGB", (240, 120), color="white").save(image_path)
    short_note = _note(
        "The **key idea** uses the formula ∑xᵢ and is represented below.\n\n"
        "| Layer | Role |\n| --- | --- |\n| Input | Receives data |\n| Output | Produces a result |\n\n"
        "```python\nprint('study')\n```\n\n"
        "Local debug: http://127.0.0.1:8000/api/health\n"
        "Internal application path: /backend/app/main.py",
        frame_id=4,
        items_json=json.dumps(["An additional structured takeaway."]),
    )
    short_pdf = build_pdf("Neural Networks", [short_note], {4: str(image_path)})
    long_description = "\n\n".join(
        f"### Topic {index}\n" + ("A detailed explanation of this important concept. " * 22)
        for index in range(45)
    )
    long_description += "\n\n| Step | Explanation |\n| --- | --- |\n"
    long_description += "\n".join(
        f"| {index} | " + ("A table row that must remain readable across page breaks. " * 2) + "|"
        for index in range(60)
    )
    long_note = _note(long_description)
    long_pdf = build_pdf("Neural Networks", [long_note])

    assert _pdf_page_count(short_pdf) == 1
    assert b"/Subtype /Image" in short_pdf
    assert b"localhost" not in short_pdf.lower()
    assert b"127.0.0.1" not in short_pdf
    assert b"/api/health" not in short_pdf
    assert b"/backend/app/main.py" not in short_pdf
    assert _pdf_page_count(long_pdf) > 1


def test_docx_export_preserves_content_tables_code_images_and_sanitizes_details(tmp_path):
    image_path = tmp_path / "diagram.png"
    Image.new("RGB", (240, 120), color="white").save(image_path)
    note = _note(
        "### Comparison\n"
        "| Method | Complexity |\n| --- | --- |\n| Search | O(n) |\n\n"
        "Use **clear notation** and `n` for the input size.\n\n"
        "Visit http://localhost:8000/api/debug and see "
        "C:\\internal\\backend\\secret.log.\n"
        "Debugging information: service trace details.\n\n"
        "```python\nfor item in items:\n    print(item)\n```",
        code_snippet="def square(value):\n    return value * value",
        code_explanation="- Returns the square of a value.",
        frame_id=7,
        items_json=json.dumps(["Structured takeaway without local URLs."]),
    )

    document_bytes = build_docx("Algorithms", [note], {7: str(image_path)})
    document = Document(BytesIO(document_bytes))
    paragraphs = "\n".join(paragraph.text for paragraph in document.paragraphs)
    with zipfile.ZipFile(BytesIO(document_bytes)) as package:
        xml_text = b"".join(
            package.read(name)
            for name in package.namelist()
            if name.endswith(".xml")
        ).decode("utf-8", errors="ignore")

    assert document.tables
    table_text = "\n".join(
        cell.text for table in document.tables for row in table.rows for cell in row.cells
    )
    assert "O(n)" in table_text
    assert "def square(value):" in paragraphs
    assert "Structured takeaway without local URLs." in paragraphs
    assert "Comparison" in paragraphs
    assert "localhost" not in xml_text.lower()
    assert "127.0.0.1" not in xml_text
    assert "api/debug" not in xml_text.lower()
    assert "internal" not in xml_text.lower()
    assert "debugging information" not in xml_text.lower()
    assert any("image" in relationship.reltype for relationship in document.part.rels.values())
    assert "w:tblHeader" in xml_text
    assert "w:tblLayout" in xml_text
    assert "w:cantSplit" in xml_text
    assert "F1F5F9" in xml_text
    assert "F8FAFC" in xml_text
    assert "Word export remains editable" not in xml_text


def test_unicode_symbols_are_preserved_in_pdf_and_docx(tmp_path):
    note = _note(
        "The variables α, β and γ satisfy x₂ → y₃ ≤ z₄. "
        "Special text: ΔΣΩ, 入門, 45°, ±, √, ∑, ⟶.",
        code_snippet="def formula(α, β):\n    return α² + β²",
    )

    pdf_bytes = build_pdf("Unicode and Mathematics", [note])
    docx_bytes = build_docx("Unicode and Mathematics", [note])
    document = Document(BytesIO(docx_bytes))
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)

    assert _pdf_page_count(pdf_bytes) >= 1
    assert "α" in text
    assert "β" in text
    assert "⟶" in text
    assert "入門" in text
    inline_markup = _inline_markup("Use `print()` for output.")
    assert 'backColor="#F1F5F9"' in inline_markup
    assert 'color="#334155"' in inline_markup
    assert "text-pink" not in inline_markup


def test_long_docx_export_keeps_final_sections_editable():
    notes = [
        _note(f"### Topic {index}\n" + ("A detailed explanation. " * 35))
        for index in range(35)
    ]

    document_bytes = build_docx("Algorithms", notes)
    document = Document(BytesIO(document_bytes))
    paragraphs = "\n".join(paragraph.text for paragraph in document.paragraphs)

    assert "Topic 34" in paragraphs
    assert len(document.paragraphs) >= 70
