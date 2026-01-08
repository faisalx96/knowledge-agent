"""
Directory listing tool.
Pattern from: Deep Agents (ls_info with metadata)
"""
from datetime import datetime
from langchain_core.tools import tool

from src.tools.config import get_knowledge_dir


@tool
def ls(path: str | None = None, pattern: str | None = None) -> str:
    """
    List directory contents with metadata.

    Args:
        path: Directory to list, relative to knowledge base (defaults to root)
        pattern: Optional glob pattern to filter results

    Returns:
        Directory listing with file sizes and modification times
    """
    base = get_knowledge_dir()
    dir_path = base / path if path else base

    if not dir_path.exists():
        return f"Error: Path '{path}' does not exist in knowledge base"

    if not dir_path.is_dir():
        return f"Error: '{path}' is not a directory"

    items = list(dir_path.iterdir()) if not pattern else list(dir_path.glob(pattern))
    items.sort(key=lambda p: (not p.is_dir(), p.name.lower()))

    lines = [f"Directory: {dir_path}\n"]
    for item in items[:100]:
        if item.is_dir():
            lines.append(f"  [DIR]  {item.name}/")
        else:
            size = item.stat().st_size
            mtime = datetime.fromtimestamp(item.stat().st_mtime)
            size_str = _format_size(size)
            lines.append(f"  [FILE] {item.name:<40} {size_str:>10} {mtime:%Y-%m-%d %H:%M}")

    return "\n".join(lines)


def _format_size(size: int) -> str:
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"
