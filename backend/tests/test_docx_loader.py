import pytest
from pathlib import Path
from rag_assistant.ingestion.docx_loader import load_data_from_docx

SAMPLE_DOCX = Path(__file__).resolve().parents[1] / "data" / "pdfs" / "AI_Engineer_Work_and_Study_Plan_v2.docx"


def test_file_not_found() -> None:
    with pytest.raises(FileNotFoundError):
        load_data_from_docx("non_existent_file.docx")


def test_returns_correct_shape() -> None:
    pages = load_data_from_docx(str(SAMPLE_DOCX))
    assert len(pages) > 0
    for page in pages:
        assert "page_number" in page
        assert "text" in page
        assert "spans" in page


def test_sections_split_on_headings() -> None:
    # document has multiple headings — must produce more than one section
    pages = load_data_from_docx(str(SAMPLE_DOCX))
    assert len(pages) > 1


def test_spans_have_required_keys() -> None:
    pages = load_data_from_docx(str(SAMPLE_DOCX))
    required_keys = {"text", "size", "page_number", "block_number", "font", "flags", "style"}
    for page in pages:
        for span in page["spans"]:
            assert required_keys.issubset(span.keys())
