# Knowledge Base Retrieval Agent

An LLM-powered agent that retrieves information from a markdown knowledge base using semantic search and file tools.

## Features

- **Auto-indexing** - Automatically indexes markdown files on first use (no manual step)
- **Semantic search** - Find content by meaning using ChromaDB embeddings
- **File tools** - grep, glob, read, ls for precise retrieval

## Installation

```bash
pip install git+https://gitlab.com/your-org/estishraf-knowledge-base.git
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
)

# Async
result = await agent.ask("What tables exist?")

# Sync
result = agent.ask_sync("What tables exist?")
```

All 5 parameters are required (via argument or env var). Missing any will raise `ValueError`.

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
1. Scans your `knowledge_dir` for all `.md` files
2. Chunks documents and generates embeddings via your API
3. Stores the vector index at `{knowledge_dir}/.chroma/`

Subsequent runs use the cached index. Re-indexing happens automatically when files change.

### Re-index

To force re-indexing, delete the `.chroma` folder:

```bash
rm -rf /path/to/knowledge/.chroma
```

## Requirements

- Python 3.10+
- ripgrep (`brew install ripgrep` or `apt install ripgrep`)
- OpenAI-compatible API (OpenRouter, vLLM, Azure OpenAI, etc.)
