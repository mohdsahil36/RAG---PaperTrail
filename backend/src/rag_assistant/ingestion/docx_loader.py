from docx import Document
from pathlib import Path

def is_docx_heading(para) -> bool:
    style = para.style.name if para.style else ""

    if style.startswith("Heading"):
        return True

    if style == "Normal":
        for run in para.runs:
            if run.text.strip():       # skip empty runs
                if not run.bold:       # found one non-bold run — not a heading
                    return False
        return True                    # every non-empty run was bold — informal heading

    return False


def load_data_from_docx(file_path: str) -> list[dict]:
    if not Path(file_path).exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    doc = Document(file_path)
    pages = []
    section_index = 0
    current_spans = []
    current_text_parts = []

    for i, para in enumerate(doc.paragraphs):
        text = para.text.strip()
        if not text:
            continue

        style = "heading" if is_docx_heading(para) else "body"

        if style == "heading" and current_spans:
            # close current section, start a new one
            pages.append({
                "page_number": section_index,
                "text": "\n\n".join(current_text_parts),
                "spans": current_spans,
            })
            section_index += 1
            current_spans = []
            current_text_parts = []

        current_spans.append({
            "text": text,
            "size": 0.0,
            "page_number": section_index,
            "block_number": i,
            "font": "",
            "flags": 0,
            "style": style,
        })
        current_text_parts.append(text)

    # close the last section
    if current_spans:
        pages.append({
            "page_number": section_index,
            "text": "\n\n".join(current_text_parts),
            "spans": current_spans,
        })

    return pages
