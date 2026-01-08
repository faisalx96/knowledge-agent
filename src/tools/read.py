"""
File reading tool with pagination.
Pattern from: Deep Agents (offset/limit), Claude Code
"""
from pathlib import Path
from langchain_core.tools import tool

from src.tools.config import get_knowledge_dir


@tool
def read_file(
    file_path: str,
    offset: int = 0,
    limit: int = 500,
    base_path: str | None = None
) -> str:
    """
    Read file contents with optional pagination.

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

    try:
        with open(full_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        total_lines = len(lines)
        selected = lines[offset:offset + limit]

        # Format with line numbers
        numbered = []
        for i, line in enumerate(selected, start=offset + 1):
            numbered.append(f"{i:4d} | {line.rstrip()}")

        header = f"[{file_path}] Lines {offset + 1}-{offset + len(selected)} of {total_lines}"
        return header + "\n" + "\n".join(numbered)

    except UnicodeDecodeError:
        return f"Error: Cannot read '{file_path}' as text"
