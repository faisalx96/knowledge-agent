#!/usr/bin/env python3
"""
Run the knowledge retrieval agent with full visibility.
"""
import asyncio
import time
import argparse
import sys
import os
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
from rich.console import Console

from src.agent.graph import KnowledgeAgent, create_knowledge_agent, run_agent
from src.visibility.console import (
    RichAgentCallback,
    print_agent_header,
    print_summary
)
from src.visibility.langfuse_handler import get_langfuse_handler
from langfuse import get_client

# Load environment variables
load_dotenv()

console = Console()


async def main(query: str, knowledge_dir: str = None, thread_id: str = "default"):
    # Create KnowledgeAgent to validate config and initialize tools
    try:
        if knowledge_dir:
            agent_client = KnowledgeAgent(knowledge_dir=knowledge_dir)
        else:
            agent_client = KnowledgeAgent()
    except ValueError as e:
        console.print(f"[red]Configuration error: {e}[/red]")
        sys.exit(1)

    console.print(f"[dim]Knowledge directory: {agent_client.knowledge_dir}[/dim]")

    # Setup callbacks
    rich_callback = RichAgentCallback()
    callbacks = [rich_callback]

    # Add Langfuse if configured
    try:
        langfuse_callback = get_langfuse_handler()
        callbacks.append(langfuse_callback)
        console.print("[dim]Langfuse tracing enabled[/dim]")
    except ValueError:
        console.print("[dim]Langfuse not configured (optional)[/dim]")

    # Create the LangGraph agent with callbacks
    agent = create_knowledge_agent(
        knowledge_dir=agent_client.knowledge_dir,
        api_key=agent_client.api_key,
        base_url=agent_client.base_url,
        model=agent_client.model,
        callbacks=callbacks
    )

    # Print header
    print_agent_header(query)

    # Run agent
    start_time = time.time()

    try:
        result = await run_agent(
            query=query,
            agent=agent,
            callbacks=callbacks,
            thread_id=thread_id,
        )

        duration = time.time() - start_time

        # Print summary
        print_summary(
            steps=rich_callback.step_count,
            tools_used=rich_callback.tools_used,
            duration=duration,
            prompt_tokens=rich_callback.total_prompt_tokens,
            completion_tokens=rich_callback.total_completion_tokens,
            total_tokens=rich_callback.total_tokens,
            actual_cost=rich_callback.total_cost,
            tool_output_chars=rich_callback.tool_output_chars,
            tool_output_tokens=rich_callback.tool_output_tokens_approx,
            steps_token_history=rich_callback.steps_token_history
        )

        return result

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Knowledge Retrieval Agent")
    parser.add_argument("query", help="Question to answer")
    parser.add_argument("--knowledge-dir", help="Path to knowledge directory")
    parser.add_argument("--thread", default="default", help="Conversation thread ID")
    args = parser.parse_args()

    asyncio.run(main(args.query, args.knowledge_dir, args.thread))

    # Flush Langfuse traces before exit
    try:
        get_client().flush()
    except Exception:
        pass
