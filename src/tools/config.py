"""
Tool configuration - set by KnowledgeAgent at runtime.
"""
from pathlib import Path

# Module-level knowledge directory (set by init_tools)
_knowledge_dir: str = "./knowledge"


def init_tools(knowledge_dir: str):
    """
    Initialize tools with the knowledge directory.

    Called by KnowledgeAgent during initialization.
    """
    global _knowledge_dir
    _knowledge_dir = knowledge_dir


def get_knowledge_dir() -> Path:
    """Get the current knowledge directory as a Path."""
    return Path(_knowledge_dir)
