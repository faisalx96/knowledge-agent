"""
ChromaDB-based indexer for knowledge base documents.

Automatically indexes markdown files for semantic search using
embedded ChromaDB with OpenAI-compatible embeddings.
"""
import hashlib
import json
from pathlib import Path
from typing import Optional

import chromadb
from chromadb.config import Settings
from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction


# Supported file extensions for indexing
DEFAULT_EXTENSIONS = [
    ".md",      # Markdown
    ".txt",     # Plain text
    ".rst",     # reStructuredText
    ".json",    # JSON (for schema definitions)
    ".yaml",    # YAML
    ".yml",     # YAML
    ".sql",     # SQL files
    ".py",      # Python (for docstrings/comments)
    ".js",      # JavaScript
    ".ts",      # TypeScript
]


class KnowledgeIndexer:
    """
    Index text files into ChromaDB for semantic search.

    Stores the index at {knowledge_dir}/.chroma for persistence.
    Uses OpenAI-compatible API for embeddings (works with OpenRouter, vLLM, etc.).
    """

    def __init__(
        self,
        knowledge_dir: str,
        api_key: str,
        base_url: str,
        embedding_model: str = "openai/text-embedding-3-small",
        extensions: list[str] = None,
    ):
        self.knowledge_dir = Path(knowledge_dir)
        self.chroma_path = self.knowledge_dir / ".chroma"
        self.index_meta_path = self.chroma_path / "index_meta.json"
        self.extensions = extensions or DEFAULT_EXTENSIONS

        # OpenAI-compatible embedding function
        self.embedding_fn = OpenAIEmbeddingFunction(
            api_key=api_key,
            api_base=base_url,
            model_name=embedding_model,
        )

        # PersistentClient - stores index as files
        self.client = chromadb.PersistentClient(
            path=str(self.chroma_path),
            settings=Settings(anonymized_telemetry=False)
        )
        self.collection = self.client.get_or_create_collection(
            name="knowledge",
            metadata={"hnsw:space": "cosine"},
            embedding_function=self.embedding_fn,
        )

    def get_collection(self):
        """Return the ChromaDB collection for queries."""
        return self.collection

    def needs_indexing(self) -> bool:
        """
        Check if indexing is needed.

        Returns True if:
        - Index doesn't exist
        - Any markdown file has been modified since last index
        - Any new markdown files exist
        """
        if not self.chroma_path.exists():
            return True

        if not self.index_meta_path.exists():
            return True

        # Load previous index metadata
        try:
            with open(self.index_meta_path) as f:
                index_meta = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return True

        indexed_files = index_meta.get("files", {})

        # Check all current files with supported extensions
        for file_path in self._get_indexable_files():
            rel_path = str(file_path.relative_to(self.knowledge_dir))
            current_mtime = file_path.stat().st_mtime

            # New file or modified file
            if rel_path not in indexed_files:
                return True
            if indexed_files[rel_path] < current_mtime:
                return True

        return False

    def _get_indexable_files(self):
        """Yield all files matching supported extensions."""
        for file_path in self.knowledge_dir.rglob("*"):
            # Skip hidden directories (like .chroma itself)
            if any(part.startswith('.') for part in file_path.parts):
                continue
            # Check extension
            if file_path.suffix.lower() in self.extensions:
                yield file_path

    def index_all(self, force: bool = False):
        """
        Index all supported files in knowledge_dir.

        Args:
            force: If True, re-index everything even if not needed
        """
        if not force and not self.needs_indexing():
            return

        documents = []
        metadatas = []
        ids = []
        file_mtimes = {}

        for file_path in self._get_indexable_files():
            try:
                content = file_path.read_text(encoding='utf-8')
            except UnicodeDecodeError:
                continue

            rel_path = str(file_path.relative_to(self.knowledge_dir))
            mtime = file_path.stat().st_mtime
            file_mtimes[rel_path] = mtime

            # Chunk the document
            chunks = self._chunk_text(content)

            for i, chunk in enumerate(chunks):
                # Skip empty chunks
                if not chunk.strip():
                    continue

                doc_id = self._content_hash(f"{rel_path}:{i}:{chunk[:100]}")
                documents.append(chunk)
                metadatas.append({
                    "path": rel_path,
                    "chunk_index": i,
                    "total_chunks": len(chunks),
                })
                ids.append(doc_id)

        if documents:
            # Clear existing and add all (simpler than incremental for now)
            # ChromaDB handles duplicates via upsert
            self.collection.upsert(
                documents=documents,
                metadatas=metadatas,
                ids=ids
            )

        # Save index metadata for incremental checks
        self._save_index_meta(file_mtimes)

    def _chunk_text(
        self,
        text: str,
        chunk_size: int = 1000,
        overlap: int = 200
    ) -> list[str]:
        """
        Split text into overlapping chunks.

        Args:
            text: The text to chunk
            chunk_size: Maximum characters per chunk
            overlap: Characters to overlap between chunks

        Returns:
            List of text chunks
        """
        if len(text) <= chunk_size:
            return [text]

        chunks = []
        start = 0

        while start < len(text):
            end = start + chunk_size

            # Try to break at a paragraph or sentence boundary
            if end < len(text):
                # Look for paragraph break
                para_break = text.rfind('\n\n', start, end)
                if para_break > start + chunk_size // 2:
                    end = para_break + 2
                else:
                    # Look for sentence break
                    for sep in ['. ', '.\n', '! ', '? ']:
                        sent_break = text.rfind(sep, start, end)
                        if sent_break > start + chunk_size // 2:
                            end = sent_break + len(sep)
                            break

            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)

            # Move forward, accounting for overlap
            start = end - overlap if end < len(text) else end

        return chunks

    def _content_hash(self, content: str) -> str:
        """Generate unique ID from content."""
        return hashlib.md5(content.encode()).hexdigest()

    def _save_index_meta(self, file_mtimes: dict):
        """Save index metadata for incremental indexing."""
        self.chroma_path.mkdir(parents=True, exist_ok=True)
        with open(self.index_meta_path, 'w') as f:
            json.dump({"files": file_mtimes}, f)
