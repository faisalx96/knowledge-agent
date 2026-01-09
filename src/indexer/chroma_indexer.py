"""
ChromaDB-based indexer for knowledge base documents.

Automatically indexes documents for semantic search using
embedded ChromaDB with OpenAI-compatible embeddings.

Supports: Markdown, text, PDF, DOCX, XLSX, PPTX, CSV, and more.
"""
import hashlib
import json
from pathlib import Path
from typing import Optional

import chromadb
from chromadb.config import Settings
from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction


# Text-based files (read directly)
TEXT_EXTENSIONS = [
    ".md",      # Markdown
    ".txt",     # Plain text
    ".rst",     # reStructuredText
    ".json",    # JSON
    ".yaml",    # YAML
    ".yml",     # YAML
    ".sql",     # SQL files
    ".py",      # Python
    ".js",      # JavaScript
    ".ts",      # TypeScript
    ".csv",     # CSV (can also use unstructured for better table handling)
]

# Binary files (require unstructured for extraction)
BINARY_EXTENSIONS = [
    ".pdf",     # PDF documents
    ".docx",    # Word documents
    ".xlsx",    # Excel spreadsheets
    ".pptx",    # PowerPoint presentations
]

# All supported extensions
DEFAULT_EXTENSIONS = TEXT_EXTENSIONS + BINARY_EXTENSIONS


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

    def _extract_text(self, file_path: Path) -> str:
        """
        Extract text content from a file.

        For text files: reads directly.
        For binary files (PDF, DOCX, etc.): uses unstructured library.
        """
        suffix = file_path.suffix.lower()

        # Binary files - use unstructured (check first!)
        if suffix in BINARY_EXTENSIONS:
            return self._extract_binary(file_path, suffix)

        # Text files - read directly
        if suffix in TEXT_EXTENSIONS:
            return file_path.read_text(encoding='utf-8')

        # Fallback - try reading as text
        try:
            return file_path.read_text(encoding='utf-8')
        except UnicodeDecodeError:
            raise RuntimeError(f"Cannot read '{file_path.name}' - unsupported binary format")

    def _extract_binary(self, file_path: Path, suffix: str) -> str:
        """Extract text from binary files using unstructured or fallback methods."""
        # Try unstructured first
        try:
            from unstructured.partition.auto import partition
            elements = partition(str(file_path))
            return "\n\n".join(str(el) for el in elements)
        except ImportError:
            pass  # Try fallbacks
        except Exception:
            pass  # Try fallbacks

        # Fallback for Excel files
        if suffix in ['.xlsx', '.xls']:
            return self._extract_excel(file_path)

        # Fallback for DOCX
        if suffix == '.docx':
            return self._extract_docx(file_path)

        # Fallback for PPTX
        if suffix == '.pptx':
            return self._extract_pptx(file_path)

        # Fallback for PDF
        if suffix == '.pdf':
            return self._extract_pdf(file_path)

        raise RuntimeError(f"Cannot extract text from {suffix} file")

    def _extract_excel(self, file_path: Path) -> str:
        """Extract text from Excel files using openpyxl."""
        try:
            import openpyxl
        except ImportError:
            raise RuntimeError("Install openpyxl: pip install openpyxl")

        wb = openpyxl.load_workbook(file_path, data_only=True)
        texts = []

        for sheet in wb.worksheets:
            texts.append(f"## Sheet: {sheet.title}\n")
            for row in sheet.iter_rows(values_only=True):
                # Filter out None values and join
                row_text = " | ".join(str(c) for c in row if c is not None)
                if row_text.strip():
                    texts.append(row_text)

        return "\n".join(texts)

    def _extract_docx(self, file_path: Path) -> str:
        """Extract text from Word documents using python-docx."""
        try:
            from docx import Document
        except ImportError:
            raise RuntimeError("Install python-docx: pip install python-docx")

        doc = Document(file_path)
        return "\n\n".join(para.text for para in doc.paragraphs if para.text.strip())

    def _extract_pptx(self, file_path: Path) -> str:
        """Extract text from PowerPoint files using python-pptx."""
        try:
            from pptx import Presentation
        except ImportError:
            raise RuntimeError("Install python-pptx: pip install python-pptx")

        prs = Presentation(file_path)
        texts = []

        for slide_num, slide in enumerate(prs.slides, 1):
            slide_texts = []
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    slide_texts.append(shape.text)
            if slide_texts:
                texts.append(f"## Slide {slide_num}\n" + "\n".join(slide_texts))

        return "\n\n".join(texts)

    def _extract_pdf(self, file_path: Path) -> str:
        """Extract text from PDF files using pypdf."""
        try:
            from pypdf import PdfReader
        except ImportError:
            raise RuntimeError("Install pypdf: pip install pypdf")

        reader = PdfReader(file_path)
        texts = []

        for page_num, page in enumerate(reader.pages, 1):
            text = page.extract_text()
            if text and text.strip():
                texts.append(f"## Page {page_num}\n{text}")

        return "\n\n".join(texts)

    def index_all(self, force: bool = False, verbose: bool = True):
        """
        Index all supported files in knowledge_dir.

        Args:
            force: If True, re-index everything even if not needed
            verbose: If True, print progress to stdout
        """
        if not force and not self.needs_indexing():
            return

        documents = []
        metadatas = []
        ids = []
        file_mtimes = {}
        failed_files = []

        # Collect all files first to show progress
        all_files = list(self._get_indexable_files())
        total_files = len(all_files)

        if verbose and total_files > 0:
            print(f"Indexing {total_files} files...")

        for idx, file_path in enumerate(all_files, 1):
            rel_path = str(file_path.relative_to(self.knowledge_dir))

            if verbose:
                print(f"  [{idx}/{total_files}] {rel_path}", end="")

            try:
                content = self._extract_text(file_path)
            except Exception as e:
                failed_files.append((rel_path, str(e)))
                if verbose:
                    print(f" [FAILED: {e}]")
                continue

            if not content or not content.strip():
                if verbose:
                    print(" [EMPTY]")
                continue

            mtime = file_path.stat().st_mtime
            file_mtimes[rel_path] = mtime

            # Chunk the document
            chunks = self._chunk_text(content)
            chunk_count = 0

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
                chunk_count += 1

            if verbose:
                print(f" [{chunk_count} chunks]")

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

        # Print summary
        if verbose:
            indexed_count = len(file_mtimes)
            chunk_count = len(documents)
            print(f"Indexed {indexed_count} files ({chunk_count} chunks)")
            if failed_files:
                print(f"Failed to index {len(failed_files)} files:")
                for path, error in failed_files:
                    print(f"  - {path}: {error}")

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
