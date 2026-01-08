"""
Glob tool for file pattern matching.
Pattern from: Deep Agents, OpenCode
"""
from langchain_core.tools import tool

from src.tools.config import get_knowledge_dir


@tool
def glob(pattern: str, path: str | None = None) -> str:
    """
    Find files matching a glob pattern.

    Args:
        pattern: Glob pattern (e.g., "**/*.md", "schema/tables/*.md")
        path: Subdirectory to search from, relative to knowledge base (defaults to root)

    Returns:
        List of matching file paths, sorted by modification time (newest first)
    """
    base = get_knowledge_dir()
    search_path = base / path if path else base

    if not search_path.exists():
        return f"Error: Path '{path}' does not exist in knowledge base"

    matches = list(search_path.glob(pattern))
    # Sort by modification time, newest first
    matches.sort(key=lambda p: p.stat().st_mtime, reverse=True)

    if not matches:
        return f"No files matching '{pattern}' found"

    results = [str(p.relative_to(base)) for p in matches[:100]]
    return "\n".join(results)
