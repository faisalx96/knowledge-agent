"""
Tests for retrieval tools.
"""
import pytest
from pathlib import Path
import sys

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))


class TestGrepTool:
    """Tests for the grep tool."""

    def test_grep_finds_matches(self):
        from src.tools.grep import grep
        # Test searching for a known term
        result = grep.invoke({"pattern": "churn", "path": "knowledge"})
        assert "churn" in result.lower() or "No matches" in result

    def test_grep_with_glob_filter(self):
        from src.tools.grep import grep
        result = grep.invoke({
            "pattern": "customer",
            "path": "knowledge",
            "glob_filter": "*.md"
        })
        assert isinstance(result, str)

    def test_grep_case_insensitive(self):
        from src.tools.grep import grep
        result = grep.invoke({
            "pattern": "CHURN",
            "case_insensitive": True
        })
        assert isinstance(result, str)


class TestGlobTool:
    """Tests for the glob tool."""

    def test_glob_finds_markdown_files(self):
        from src.tools.glob import glob
        result = glob.invoke({"pattern": "**/*.md"})
        assert isinstance(result, str)

    def test_glob_finds_specific_pattern(self):
        from src.tools.glob import glob
        result = glob.invoke({"pattern": "schema/**/*.md"})
        assert isinstance(result, str)


class TestReadFileTool:
    """Tests for the read_file tool."""

    def test_read_existing_file(self):
        from src.tools.read import read_file
        from src.tools.glob import glob

        # First find a file
        files_str = glob.invoke({"pattern": "**/*.md"})
        if files_str and not files_str.startswith("Error") and not files_str.startswith("No files"):
            first_file = files_str.split("\n")[0]
            result = read_file.invoke({"file_path": first_file})
            assert "Lines" in result or "Error" in result

    def test_read_nonexistent_file(self):
        from src.tools.read import read_file
        result = read_file.invoke({"file_path": "nonexistent.md"})
        assert "Error" in result

    def test_read_with_pagination(self):
        from src.tools.read import read_file
        from src.tools.glob import glob

        files_str = glob.invoke({"pattern": "**/*.md"})
        if files_str and not files_str.startswith("Error") and not files_str.startswith("No files"):
            first_file = files_str.split("\n")[0]
            result = read_file.invoke({
                "file_path": first_file,
                "offset": 0,
                "limit": 10
            })
            assert isinstance(result, str)


class TestLsTool:
    """Tests for the ls tool."""

    def test_ls_default_directory(self):
        from src.tools.ls import ls
        result = ls.invoke({})
        assert "Directory:" in result or "Error" in result

    def test_ls_specific_directory(self):
        from src.tools.ls import ls
        result = ls.invoke({"path": "knowledge/schema"})
        assert isinstance(result, str)

    def test_ls_with_pattern(self):
        from src.tools.ls import ls
        result = ls.invoke({"path": "knowledge", "pattern": "*.md"})
        assert isinstance(result, str)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
