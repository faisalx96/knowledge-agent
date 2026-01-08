"""
Grep tool using ripgrep (rg).
Pattern from: Claude Code, OpenCode, Deep Agents
"""
import subprocess
import json
from typing import Literal
from langchain_core.tools import tool

from src.tools.config import get_knowledge_dir


@tool
def grep(
    pattern: str,
    path: str | None = None,
    glob_filter: str | None = None,
    output_mode: Literal["files_with_matches", "content", "count"] = "content",
    case_insensitive: bool = True,
    context_lines: int = 0,
    max_results: int = 50
) -> str:
    """
    Search file contents using ripgrep.

    Args:
        pattern: Regex pattern to search for
        path: Directory to search in (defaults to knowledge base)
        glob_filter: Optional glob to filter files (e.g., "*.md")
        output_mode:
            - "files_with_matches": Only show file paths
            - "content": Show matching lines with context
            - "count": Show match counts per file
        case_insensitive: Ignore case when searching
        context_lines: Lines of context before/after match
        max_results: Maximum results to return

    Returns:
        Search results formatted based on output_mode
    """
    base = get_knowledge_dir()
    search_path = str(base / path) if path else str(base)
    cmd = ["rg", "--json"]

    if case_insensitive:
        cmd.append("-i")

    if output_mode == "files_with_matches":
        cmd.append("-l")
    elif output_mode == "count":
        cmd.append("-c")

    if context_lines > 0:
        cmd.extend(["-C", str(context_lines)])

    if glob_filter:
        cmd.extend(["--glob", glob_filter])

    cmd.extend(["-m", str(max_results)])  # Max matches per file
    cmd.extend([pattern, search_path])

    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=30
        )
        return _format_rg_output(result.stdout, output_mode, max_results)
    except subprocess.TimeoutExpired:
        return "Error: Search timed out"
    except FileNotFoundError:
        return "Error: ripgrep (rg) not found. Please install it."


def _format_rg_output(raw: str, mode: str, limit: int) -> str:
    """Parse ripgrep JSON output into readable format."""
    if not raw.strip():
        return "No matches found."

    results = []
    for line in raw.strip().split('\n')[:limit * 3]:  # Account for context
        try:
            data = json.loads(line)
            if data.get("type") == "match":
                match_data = data["data"]
                path = match_data["path"]["text"]
                line_num = match_data["line_number"]
                text = match_data["lines"]["text"].strip()
                results.append(f"{path}:{line_num}: {text}")
        except json.JSONDecodeError:
            continue

    return "\n".join(results[:limit]) if results else "No matches found."
