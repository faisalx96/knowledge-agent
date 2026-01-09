"""
Grep tool - uses ripgrep (rg) if available, falls back to standard grep.
Pattern from: Claude Code, OpenCode, Deep Agents
"""
import subprocess
import shutil
import json
from typing import Literal
from langchain_core.tools import tool

from src.tools.config import get_knowledge_dir


# Check which grep is available at module load
_HAS_RIPGREP = shutil.which("rg") is not None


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
    Search file contents using ripgrep (or standard grep as fallback).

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
    if _HAS_RIPGREP:
        return _grep_ripgrep(pattern, path, glob_filter, output_mode,
                            case_insensitive, context_lines, max_results)
    else:
        return _grep_standard(pattern, path, glob_filter, output_mode,
                             case_insensitive, context_lines, max_results)


def _grep_ripgrep(
    pattern: str,
    path: str | None,
    glob_filter: str | None,
    output_mode: str,
    case_insensitive: bool,
    context_lines: int,
    max_results: int
) -> str:
    """Search using ripgrep (rg)."""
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
        return "Error: ripgrep (rg) not found."


def _grep_standard(
    pattern: str,
    path: str | None,
    glob_filter: str | None,
    output_mode: str,
    case_insensitive: bool,
    context_lines: int,
    max_results: int
) -> str:
    """Search using standard grep (fallback for air-gapped environments)."""
    base = get_knowledge_dir()
    search_path = str(base / path) if path else str(base)

    # Build grep command
    cmd = ["grep", "-r", "-n"]  # recursive, line numbers

    if case_insensitive:
        cmd.append("-i")

    if output_mode == "files_with_matches":
        cmd.append("-l")
    elif output_mode == "count":
        cmd.append("-c")

    if context_lines > 0:
        cmd.extend(["-C", str(context_lines)])

    # Add pattern and path
    cmd.extend([pattern, search_path])

    # For glob filtering, use --include
    if glob_filter:
        cmd.insert(1, f"--include={glob_filter}")

    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=30
        )
        return _format_grep_output(result.stdout, output_mode, max_results, base)
    except subprocess.TimeoutExpired:
        return "Error: Search timed out"
    except FileNotFoundError:
        return "Error: grep not found."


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


def _format_grep_output(raw: str, mode: str, limit: int, base) -> str:
    """Parse standard grep output into readable format."""
    if not raw.strip():
        return "No matches found."

    lines = raw.strip().split('\n')[:limit]

    # Make paths relative to knowledge base
    results = []
    base_str = str(base)
    for line in lines:
        if line.startswith(base_str):
            line = line[len(base_str):].lstrip('/')
        results.append(line)

    return "\n".join(results) if results else "No matches found."
