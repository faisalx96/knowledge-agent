"""
File reading tool with pagination.
Supports text files and binary documents (PDF, DOCX, XLSX, PPTX).
"""
from pathlib import Path
from langchain_core.tools import tool

from src.tools.config import get_knowledge_dir


# Binary file extensions that need special handling
BINARY_EXTENSIONS = ['.pdf', '.docx', '.xlsx', '.xls', '.pptx']


@tool
def read_file(
    file_path: str,
    offset: int = 0,
    limit: int = 500,
    base_path: str | None = None
) -> str:
    """
    Read file contents with optional pagination.

    Supports text files and documents (PDF, DOCX, XLSX, PPTX).

    Args:
        file_path: Path to file (relative to base_path)
        offset: Line number to start from (0-indexed)
        limit: Maximum lines to return
        base_path: Base directory (defaults to knowledge base)

    Returns:
        File contents with line numbers
    """
    base = Path(base_path) if base_path else get_knowledge_dir()
    full_path = base / file_path

    if not full_path.exists():
        return f"Error: File '{file_path}' not found"

    if not full_path.is_file():
        return f"Error: '{file_path}' is not a file"

    # Security: prevent path traversal
    try:
        full_path.resolve().relative_to(base.resolve())
    except ValueError:
        return "Error: Path traversal not allowed"

    suffix = full_path.suffix.lower()

    # Handle binary files
    if suffix in BINARY_EXTENSIONS:
        try:
            content = _extract_binary(full_path, suffix)
            lines = content.split('\n')
        except Exception as e:
            return f"Error: Cannot read '{file_path}': {e}"
    else:
        # Text files
        try:
            with open(full_path, 'r', encoding='utf-8') as f:
                lines = [line.rstrip('\n') for line in f.readlines()]
        except UnicodeDecodeError:
            return f"Error: Cannot read '{file_path}' as text"

    total_lines = len(lines)
    selected = lines[offset:offset + limit]

    # Format with line numbers
    numbered = []
    for i, line in enumerate(selected, start=offset + 1):
        numbered.append(f"{i:4d} | {line}")

    header = f"[{file_path}] Lines {offset + 1}-{offset + len(selected)} of {total_lines}"
    return header + "\n" + "\n".join(numbered)


def _extract_binary(file_path: Path, suffix: str) -> str:
    """Extract text from binary files."""
    if suffix in ['.xlsx', '.xls']:
        return _extract_excel(file_path)
    elif suffix == '.docx':
        return _extract_docx(file_path)
    elif suffix == '.pptx':
        return _extract_pptx(file_path)
    elif suffix == '.pdf':
        return _extract_pdf(file_path)
    else:
        raise RuntimeError(f"Unsupported file type: {suffix}")


def _extract_excel(file_path: Path) -> str:
    """Extract text from Excel files."""
    import openpyxl
    wb = openpyxl.load_workbook(file_path, data_only=True)
    texts = []

    for sheet in wb.worksheets:
        texts.append(f"## Sheet: {sheet.title}")
        texts.append("")
        for row in sheet.iter_rows(values_only=True):
            row_text = " | ".join(str(c) for c in row if c is not None)
            if row_text.strip():
                texts.append(row_text)
        texts.append("")

    return "\n".join(texts)


def _extract_docx(file_path: Path) -> str:
    """Extract text from Word documents."""
    from docx import Document
    doc = Document(file_path)
    return "\n\n".join(para.text for para in doc.paragraphs if para.text.strip())


def _extract_pptx(file_path: Path) -> str:
    """Extract text from PowerPoint files."""
    from pptx import Presentation
    prs = Presentation(file_path)
    texts = []

    for slide_num, slide in enumerate(prs.slides, 1):
        slide_texts = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text.strip():
                slide_texts.append(shape.text)
        if slide_texts:
            texts.append(f"## Slide {slide_num}")
            texts.extend(slide_texts)
            texts.append("")

    return "\n".join(texts)


def _extract_pdf(file_path: Path) -> str:
    """Extract text from PDF files."""
    from pypdf import PdfReader
    reader = PdfReader(file_path)
    texts = []

    for page_num, page in enumerate(reader.pages, 1):
        text = page.extract_text()
        if text and text.strip():
            texts.append(f"## Page {page_num}")
            texts.append(text)
            texts.append("")

    return "\n".join(texts)
