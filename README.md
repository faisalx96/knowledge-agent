# Knowledge Base Retrieval Agent

An LLM-powered agent that retrieves information from a markdown knowledge base using semantic search and file tools.

## Features

- **Auto-indexing** - Automatically indexes files on first use and detects new/modified files before each query
- **Multi-format support** - Indexes Markdown, PDF, Word, Excel, PowerPoint, and more
- **Semantic search** - Find content by meaning using ChromaDB embeddings
- **File tools** - grep, glob, read, ls for precise retrieval
- **Customizable** - Add custom instructions to tailor agent behavior

## Installation

```bash
pip install -r requierments.txt
```

## Quick Start

```python
from estishraf_knowledge import KnowledgeAgent

agent = KnowledgeAgent(
    knowledge_dir="/path/to/your/docs",
    api_key="sk-...",
    base_url="https://openrouter.ai/api/v1",
    model="anthropic/claude-3.5-sonnet",
    embedding_model="openai/text-embedding-3-small",
    custom_instructions="Always respond in Arabic.",  # optional
)

result = agent.ask_sync("What tables contain employee data?")
print(result)
```

Or use environment variables:

```bash
export KNOWLEDGE_DIR=/path/to/your/docs
export OPENAI_API_KEY=sk-...
export OPENAI_BASE_URL=https://openrouter.ai/api/v1
export LLM_MODEL=anthropic/claude-3.5-sonnet
export EMBEDDING_MODEL=openai/text-embedding-3-small
```

```python
from estishraf_knowledge import KnowledgeAgent

agent = KnowledgeAgent()  # reads from env vars
result = agent.ask_sync("What tables contain employee data?")
```


## API Reference

### KnowledgeAgent

```python
agent = KnowledgeAgent(
    knowledge_dir="/data/schemas",       # or KNOWLEDGE_DIR env var
    api_key="sk-...",                    # or OPENAI_API_KEY env var
    base_url="https://...",              # or OPENAI_BASE_URL env var
    model="anthropic/claude-3.5-sonnet", # or LLM_MODEL env var
    embedding_model="openai/text-embedding-3-small",  # or EMBEDDING_MODEL env var
    top_k=10,                            # Max semantic search results (default: 10)
    min_score=0.5,                       # Min similarity threshold (default: 0.5)
    custom_instructions=None,            # Custom prompt instructions (optional)
)

# Async - automatically indexes new files before each query
result = await agent.ask("What tables exist?")

# Sync version
result = agent.ask_sync("What tables exist?")

# If you add new files to knowledge_dir, they're auto-indexed on next query.
# But you can also manually trigger indexing:
agent.reindex()              # Index new/modified files (with progress output)
agent.reindex(force=True)    # Rebuild entire index from scratch
```

All 5 parameters are required (via argument or env var). Missing any will raise `ValueError`.

### Custom Instructions

Customize agent behavior by providing custom instructions that are appended to the system prompt:

```python
# Respond in Arabic
agent = KnowledgeAgent(
    custom_instructions="Always respond in Arabic (العربية)."
)

# Domain-specific focus
agent = KnowledgeAgent(
    custom_instructions="Focus only on HR-related data. Ignore financial tables."
)

# Response format
agent = KnowledgeAgent(
    custom_instructions="""
    - Always include SQL code examples
    - Format output in markdown tables
    - Cite file paths for all claims
    """
)
```

Custom instructions are placed at the end of the system prompt for maximum effect.

## Integration Patterns

### Pattern 1: Sequential Pipeline

Use as a pre-step to gather context for another agent.

```python
from estishraf_knowledge import KnowledgeAgent

async def sql_pipeline(user_query: str) -> str:
    kb = KnowledgeAgent(
        knowledge_dir="/data/schemas",
        api_key="sk-...",
        base_url="https://openrouter.ai/api/v1",
        model="anthropic/claude-3.5-sonnet",
    )
    context = await kb.ask(f"Find schema for: {user_query}")

    sql = await your_sql_agent(
        f"Using this context:\n{context}\n\nWrite SQL for: {user_query}"
    )
    return sql
```

### Pattern 2: Tool for Parent Agent

Wrap as a LangChain tool for a parent agent.

```python
from langchain_core.tools import tool
from estishraf_knowledge import KnowledgeAgent

agent = KnowledgeAgent(
    knowledge_dir="/data/schemas",
    api_key="sk-...",
    base_url="https://openrouter.ai/api/v1",
    model="anthropic/claude-3.5-sonnet",
)

@tool
async def search_knowledge_base(query: str) -> str:
    """Search the knowledge base for schema information."""
    return await agent.ask(query)
```

### Pattern 3: Multiple Knowledge Bases

```python
from estishraf_knowledge import KnowledgeAgent

hr_kb = KnowledgeAgent(
    knowledge_dir="/data/hr_schemas",
    api_key="sk-...",
    base_url="https://openrouter.ai/api/v1",
    model="anthropic/claude-3.5-sonnet",
)

finance_kb = KnowledgeAgent(
    knowledge_dir="/data/finance_schemas",
    api_key="sk-...",
    base_url="https://openrouter.ai/api/v1",
    model="anthropic/claude-3.5-sonnet",
)

hr_info = await hr_kb.ask("Employee tables?")
finance_info = await finance_kb.ask("Budget tables?")
```

## How It Works

On first use, the agent:
1. Scans your `knowledge_dir` for supported files (`.md`, `.pdf`, `.docx`, `.xlsx`, `.pptx`, etc.)
2. Chunks documents and generates embeddings via your API
3. Stores the vector index at `{knowledge_dir}/.chroma/`

### Auto-Indexing New Files

Before each `ask()` call, the agent automatically checks for new or modified files:
- **New files** are indexed silently (no console output)
- **Modified files** are re-indexed
- **Unchanged files** use the cached embeddings

This means you can add files to your knowledge base at any time, and they'll be available on the next query.

```python
agent = KnowledgeAgent(...)

# Query works
result = await agent.ask("What is churn?")

# Add new_topic.md to knowledge/ directory...

# Next query automatically picks up the new file
result = await agent.ask("Tell me about the new topic")
```

### Manual Re-indexing

```python
# Re-index new/modified files with progress output
agent.reindex()

# Force full re-index (all files, even unchanged)
agent.reindex(force=True)
```

Or delete the index folder:

```bash
rm -rf /path/to/knowledge/.chroma
```

## Requirements

- Python 3.10+
- ripgrep (`brew install ripgrep` or `apt install ripgrep`) - optional, falls back to grep
- OpenAI-compatible API (OpenRouter, vLLM, Azure OpenAI, etc.)

### Supported File Formats

| Format | Extensions | Library |
|--------|------------|---------|
| Markdown | `.md` | Built-in |
| Text | `.txt`, `.rst`, `.json`, `.yaml`, `.sql`, `.py`, `.js`, `.ts`, `.csv` | Built-in |
| PDF | `.pdf` | pypdf |
| Word | `.docx` | python-docx |
| Excel | `.xlsx`, `.xls` | openpyxl |
| PowerPoint | `.pptx` | python-pptx |
