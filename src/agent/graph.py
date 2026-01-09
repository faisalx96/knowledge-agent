"""
LangGraph agent with parallel tool execution.
"""
import asyncio
import os
from typing import List, Annotated, TypedDict, Sequence, Optional
from langchain_openai import ChatOpenAI
from langchain_core.messages import BaseMessage, ToolMessage, AIMessage, HumanMessage, SystemMessage
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph.message import add_messages

from src.tools.grep import grep
from src.tools.glob import glob
from src.tools.read import read_file
from src.tools.ls import ls
from src.tools.semantic_chroma import semantic_search, init_semantic_search
from src.tools.config import init_tools
from src.agent.prompts import get_system_prompt
from src.indexer.chroma_indexer import KnowledgeIndexer


# State schema
class AgentState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]


# Tool registry for lookup by name
TOOLS = [grep, glob, read_file, ls, semantic_search]
TOOL_MAP = {tool.name: tool for tool in TOOLS}


async def _run_tool(tool_call, callbacks=None) -> ToolMessage:
    """Run a single tool and return ToolMessage."""
    import uuid
    tool_name = tool_call["name"]
    tool_args = tool_call["args"]
    tool_id = tool_call["id"]
    run_id = uuid.uuid4()

    tool = TOOL_MAP.get(tool_name)
    if not tool:
        return ToolMessage(
            content=f"Error: Unknown tool '{tool_name}'",
            tool_call_id=tool_id
        )

    # Notify callbacks of tool start
    serialized = {"name": tool_name}
    input_str = str(tool_args)
    if callbacks:
        for cb in callbacks:
            if hasattr(cb, 'on_tool_start'):
                try:
                    cb.on_tool_start(serialized, input_str, run_id=run_id)
                except Exception:
                    pass

    try:
        # Check if tool is async or sync
        if asyncio.iscoroutinefunction(tool.func):
            result = await tool.ainvoke(tool_args)
        else:
            # Run sync tool in thread pool to not block
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, lambda: tool.invoke(tool_args))

        result_str = str(result)

        # Notify callbacks of tool end
        if callbacks:
            for cb in callbacks:
                if hasattr(cb, 'on_tool_end'):
                    try:
                        cb.on_tool_end(result_str, run_id=run_id)
                    except Exception:
                        pass

        return ToolMessage(content=result_str, tool_call_id=tool_id)
    except Exception as e:
        error_str = f"Error: {str(e)}"
        # Notify callbacks of tool error
        if callbacks:
            for cb in callbacks:
                if hasattr(cb, 'on_tool_error'):
                    try:
                        cb.on_tool_error(e, run_id=run_id)
                    except Exception:
                        pass
        return ToolMessage(content=error_str, tool_call_id=tool_id)


# Store callbacks at module level for access in execute_tools_parallel
_current_callbacks = []


async def execute_tools_parallel(state: AgentState) -> dict:
    """Execute all tool calls from the last message in parallel."""
    last_message = state["messages"][-1]

    if not isinstance(last_message, AIMessage) or not last_message.tool_calls:
        return {"messages": []}

    # Run all tools in parallel with callbacks
    tool_messages = await asyncio.gather(*[
        _run_tool(tc, _current_callbacks) for tc in last_message.tool_calls
    ])

    return {"messages": list(tool_messages)}


def create_knowledge_agent(
    knowledge_dir: str,
    api_key: str,
    base_url: str,
    model: str,
    callbacks: List = None,
    checkpointer=None,
    custom_instructions: Optional[str] = None
):
    """
    Create a knowledge agent with parallel tool execution.

    Args:
        knowledge_dir: Path to knowledge base directory
        api_key: API key for LLM
        base_url: API base URL
        model: LLM model name
        callbacks: List of callback handlers (Rich, Langfuse, etc.)
        checkpointer: Optional checkpointer for conversation memory
        custom_instructions: Optional custom instructions appended to system prompt

    Returns:
        Compiled LangGraph agent
    """
    # OpenAI-compatible LLM (works with OpenRouter, vLLM, etc.)
    llm = ChatOpenAI(
        model=model,
        base_url=base_url,
        api_key=api_key,
        temperature=0,
        streaming=True,
        timeout=10,  # 10 second timeout
        max_retries=2,  # Retry twice on failure
        extra_body={
            "provider": {"sort": "latency"}  # Route to fastest provider
        },
    )

    # Bind tools to LLM
    llm_with_tools = llm.bind_tools(TOOLS)

    # Get system prompt with knowledge directory
    system_prompt = get_system_prompt(knowledge_dir=knowledge_dir)
    
    # Append custom instructions if provided
    if custom_instructions:
        system_prompt += f"\n\n<custom_instructions>\n{custom_instructions}\n</custom_instructions>"

    async def call_agent(state: AgentState) -> dict:
        """Call the LLM with current messages."""
        messages = state["messages"]

        # Prepend system message if not present
        if not messages or not isinstance(messages[0], SystemMessage):
            messages = [SystemMessage(content=system_prompt)] + list(messages)

        # Pass callbacks to LLM for Rich console visibility
        response = await llm_with_tools.ainvoke(
            messages,
            config={"callbacks": _current_callbacks} if _current_callbacks else None
        )
        return {"messages": [response]}

    def should_continue(state: AgentState) -> str:
        """Decide whether to continue to tools or end."""
        last_message = state["messages"][-1]

        if isinstance(last_message, AIMessage) and last_message.tool_calls:
            return "tools"
        return END

    # Build the graph
    graph = StateGraph(AgentState)

    # Add nodes
    graph.add_node("agent", call_agent)
    graph.add_node("tools", execute_tools_parallel)

    # Set entry point
    graph.set_entry_point("agent")

    # Add conditional edge from agent
    graph.add_conditional_edges(
        "agent",
        should_continue,
        {
            "tools": "tools",
            END: END
        }
    )

    # Tools always go back to agent
    graph.add_edge("tools", "agent")

    # Compile
    return graph.compile(checkpointer=checkpointer or MemorySaver())


async def run_agent(query: str, agent, callbacks: List = None, thread_id: str = "default"):
    """
    Run the agent with streaming and callbacks.
    """
    global _current_callbacks
    _current_callbacks = callbacks or []

    config = {
        "configurable": {"thread_id": thread_id},
        "callbacks": callbacks or [],
        "recursion_limit": 100,
    }

    result = None
    async for event in agent.astream(
        {"messages": [HumanMessage(content=query)]},
        config=config,
        stream_mode="updates",
    ):
        # Events contain state updates after each step
        if "agent" in event:
            messages = event["agent"].get("messages", [])
            if messages:
                last_msg = messages[-1]
                if isinstance(last_msg, AIMessage) and last_msg.content:
                    result = last_msg.content

    return result


# =============================================================================
# KnowledgeAgent Client Class
# =============================================================================


class KnowledgeAgent:
    """
    Knowledge retrieval agent client.

    A clean interface for querying a knowledge base using an LLM-powered agent.
    Automatically indexes new or modified files before each query.

    Args:
        knowledge_dir: Path to knowledge base directory (or KNOWLEDGE_DIR env var)
        api_key: API key for LLM provider (or OPENAI_API_KEY env var)
        base_url: API base URL for LLM provider (or OPENAI_BASE_URL env var)
        model: LLM model name (or LLM_MODEL env var)
        embedding_model: Embedding model name (or EMBEDDING_MODEL env var)
        top_k: Max semantic search results (default: 10)
        min_score: Min similarity threshold (default: 0.5)
        custom_instructions: Custom instructions appended to system prompt (optional)

    Raises:
        ValueError: If any required parameter is missing.

    Example:
        >>> agent = KnowledgeAgent(
        ...     knowledge_dir="/data/schemas",
        ...     api_key="sk-...",
        ...     base_url="https://openrouter.ai/api/v1",
        ...     model="anthropic/claude-3.5-sonnet",
        ...     embedding_model="openai/text-embedding-3-small",
        ... )
        >>> result = await agent.ask("What tables contain employee data?")
        >>>
        >>> # Customize agent behavior with custom instructions:
        >>> agent = KnowledgeAgent(
        ...     custom_instructions="Always respond in Arabic. Focus on HR-related queries."
        ... )
    """

    def __init__(
        self,
        knowledge_dir: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        embedding_model: Optional[str] = None,
        top_k: int = 10,
        min_score: float = 0.5,
        custom_instructions: Optional[str] = None,
    ):
        # Required: knowledge_dir
        self.knowledge_dir = knowledge_dir or os.getenv("KNOWLEDGE_DIR")
        if not self.knowledge_dir:
            raise ValueError("Missing required parameter 'knowledge_dir' or KNOWLEDGE_DIR env var")

        # Required: api_key
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("Missing required parameter 'api_key' or OPENAI_API_KEY env var")

        # Required: base_url
        self.base_url = base_url or os.getenv("OPENAI_BASE_URL")
        if not self.base_url:
            raise ValueError("Missing required parameter 'base_url' or OPENAI_BASE_URL env var")

        # Required: model
        self.model = model or os.getenv("LLM_MODEL")
        if not self.model:
            raise ValueError("Missing required parameter 'model' or LLM_MODEL env var")

        # Required: embedding_model
        self.embedding_model = embedding_model or os.getenv("EMBEDDING_MODEL")
        if not self.embedding_model:
            raise ValueError("Missing required parameter 'embedding_model' or EMBEDDING_MODEL env var")

        # Semantic search settings
        self.top_k = top_k
        self.min_score = min_score

        # Custom instructions for agent behavior
        self.custom_instructions = custom_instructions

        # Lazy initialization of the internal agent
        self._agent = None

        # Store indexer for reuse (auto-indexing on new files)
        self._indexer = None

        # Auto-index knowledge directory for semantic search
        self._ensure_indexed()

    def _ensure_indexed(self, verbose: bool = True):
        """
        Ensure knowledge directory is indexed for semantic search.

        Creates or updates the ChromaDB index at {knowledge_dir}/.chroma
        if needed (new files or modified files detected).

        Args:
            verbose: If True, print indexing progress (default for initial index)
        """
        # Initialize all tools with this knowledge directory
        init_tools(self.knowledge_dir)

        # Create indexer if not exists
        if self._indexer is None:
            self._indexer = KnowledgeIndexer(
                knowledge_dir=self.knowledge_dir,
                api_key=self.api_key,
                base_url=self.base_url,
                embedding_model=self.embedding_model,
            )

        # Index if needed (new or modified files)
        if self._indexer.needs_indexing():
            self._indexer.index_all(verbose=verbose)

        # Initialize semantic search module with settings
        init_semantic_search(
            knowledge_dir=self.knowledge_dir,
            api_key=self.api_key,
            base_url=self.base_url,
            embedding_model=self.embedding_model,
            top_k=self.top_k,
            min_score=self.min_score,
        )

    def _get_agent(self):
        """Lazy-create the LangGraph agent."""
        if self._agent is None:
            self._agent = create_knowledge_agent(
                knowledge_dir=self.knowledge_dir,
                api_key=self.api_key,
                base_url=self.base_url,
                model=self.model,
                custom_instructions=self.custom_instructions,
            )
        return self._agent

    def reindex(self, force: bool = False, verbose: bool = True):
        """
        Manually trigger re-indexing of the knowledge base.

        Args:
            force: If True, re-index all files even if unchanged (default: False)
            verbose: If True, print indexing progress (default: True)

        Example:
            >>> agent.reindex()  # Index new/modified files
            >>> agent.reindex(force=True)  # Re-index everything
        """
        if self._indexer is None:
            self._indexer = KnowledgeIndexer(
                knowledge_dir=self.knowledge_dir,
                api_key=self.api_key,
                base_url=self.base_url,
                embedding_model=self.embedding_model,
            )
        self._indexer.index_all(force=force, verbose=verbose)

    async def ask(self, query: str, auto_index: bool = True) -> str:
        """
        Query the knowledge base asynchronously.

        Automatically indexes any new or modified files before querying.

        Args:
            query: Natural language question about the knowledge base.
            auto_index: If True, check for and index new files before query (default: True)

        Returns:
            Answer string from the agent.

        Example:
            >>> result = await agent.ask("What tables contain employee data?")
        """
        # Auto-index new files (silent - no verbose output)
        if auto_index:
            self._ensure_indexed(verbose=False)

        agent = self._get_agent()
        return await run_agent(query=query, agent=agent, callbacks=[], thread_id="default")

    def ask_sync(self, query: str, auto_index: bool = True) -> str:
        """
        Query the knowledge base synchronously.

        Automatically indexes any new or modified files before querying.

        Args:
            query: Natural language question about the knowledge base.
            auto_index: If True, check for and index new files before query (default: True)

        Returns:
            Answer string from the agent.

        Example:
            >>> result = agent.ask_sync("What tables contain employee data?")
        """
        return asyncio.run(self.ask(query, auto_index=auto_index))
