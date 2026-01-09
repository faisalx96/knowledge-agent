"""
Semantic search using ChromaDB.

Provides semantic search capabilities using an embedded ChromaDB
database with OpenAI-compatible embeddings.
"""
from pathlib import Path
from typing import Optional

import chromadb
from chromadb.config import Settings
from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction
from langchain_core.tools import tool


# Module-level settings (set by init_semantic_search)
_collection = None
_knowledge_dir = None
_default_top_k = 10
_default_min_score = 0.3



def init_semantic_search(
    knowledge_dir: str,
    api_key: str,
    base_url: str,
    embedding_model: str = "openai/text-embedding-3-small",
    top_k: int = 10,
    min_score: float = 0.5
):
    """
    Initialize the ChromaDB collection for semantic search.

    Must be called before using the semantic_search tool.

    Args:
        knowledge_dir: Path to the knowledge base directory
        api_key: API key for embedding provider
        base_url: Base URL for embedding API
        embedding_model: Model name for embeddings
        top_k: Default number of results to return
        min_score: Default minimum similarity score (0-1)
    """
    global _collection, _knowledge_dir, _default_top_k, _default_min_score

    _knowledge_dir = knowledge_dir
    _default_top_k = top_k
    _default_min_score = min_score

    # OpenAI-compatible embedding function
    embedding_fn = OpenAIEmbeddingFunction(
        api_key=api_key,
        api_base=base_url,
        model_name=embedding_model,
    )

    chroma_path = Path(knowledge_dir) / ".chroma"

    client = chromadb.PersistentClient(
        path=str(chroma_path),
        settings=Settings(anonymized_telemetry=False)
    )
    _collection = client.get_or_create_collection(
        name="knowledge",
        embedding_function=embedding_fn,
    )


@tool
def semantic_search(
    query: str,
    top_k: Optional[int] = None,
    min_score: Optional[float] = None,
    path_filter: Optional[str] = None,
) -> str:
    """
    Search knowledge base by semantic similarity.

    Use this when looking for conceptually related content,
    not exact keyword matches. Good for questions like
    "how do we calculate churn?" or "revenue metrics".

    Args:
        query: Natural language query describing what you're looking for
        top_k: Number of results to return (default from config)
        min_score: Minimum similarity score 0-1 (default from config)
        path_filter: Optional path prefix to filter results (e.g., "schema/tables/")

    Returns:
        Matching content chunks with file paths and similarity scores
    """
    if _collection is None:
        return "Error: Semantic search not initialized. Knowledge base may not be indexed."

    # Use defaults from config if not specified
    effective_top_k = top_k if top_k is not None else _default_top_k
    effective_min_score = _default_min_score

    # Build where filter if path_filter provided
    where_filter = None
    if path_filter:
        # ChromaDB uses $contains for substring matching
        where_filter = {"path": {"$contains": path_filter}}

    # Retry up to 3 times for transient API failures
    last_error = None
    for attempt in range(3):
        try:
            results = _collection.query(
                query_texts=[query],
                n_results=effective_top_k,
                where=where_filter,
                include=["documents", "metadatas", "distances"]
            )
            break  # Success
        except Exception as e:
            last_error = e
            if attempt < 2:
                import time
                time.sleep(1)  # Wait 1 second before retry
    else:
        return f"Error during semantic search (after 3 attempts): {last_error}"

    # Check if we got any results
    if not results["documents"] or not results["documents"][0]:
        return "No semantically similar content found."

    output = []
    documents = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results["distances"][0]

    result_num = 0
    for doc, meta, dist in zip(documents, metadatas, distances):
        # Convert distance to similarity score
        # For cosine space, distance is 0-2 range, so similarity = 1 - (distance / 2)
        score = max(0, 1 - dist)

        # Filter by min_score
        if score < effective_min_score:
            continue

        result_num += 1
        score_pct = int(score * 100)

        path = meta.get("path", "unknown")
        chunk_idx = meta.get("chunk_index", 0)
        total_chunks = meta.get("total_chunks", 1)

        header = f"━━━ Result {result_num} ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        header += f"  Score:   {score_pct}% match\n"
        header += f"  File:    {path}\n"
        if total_chunks > 1:
            header += f"  Chunk:   {chunk_idx + 1} of {total_chunks}\n"
        header += f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"

        output.append(f"{header}\n{doc}")

    if not output:
        return f"No results found above {int(effective_min_score * 100)}% similarity threshold."

    return "\n\n".join(output)
