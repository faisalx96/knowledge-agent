"""
Rich console output for agent visibility.
Shows thinking, tool calls, and results in real-time.
"""
import re
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.markdown import Markdown
from langchain_core.callbacks import BaseCallbackHandler
from typing import Any, Dict, List
import json
import time

# Try to import bidi for Arabic/RTL text support
try:
    from bidi.algorithm import get_display
    import arabic_reshaper
    _HAS_BIDI = True
except ImportError:
    _HAS_BIDI = False

console = Console()


def fix_arabic_text(text: str) -> str:
    """
    Fix Arabic text display for terminals.
    
    Terminals don't handle RTL text well, so we need to:
    1. Reshape Arabic characters (connect letters properly)
    2. Reorder for visual display (RTL -> LTR visual order)
    """
    if not _HAS_BIDI:
        return text
    
    # Check if text contains Arabic characters
    if not re.search(r'[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]', text):
        return text
    
    # Process line by line to preserve structure
    lines = text.split('\n')
    fixed_lines = []
    
    for line in lines:
        if re.search(r'[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]', line):
            # Reshape Arabic characters (connects letters)
            reshaped = arabic_reshaper.reshape(line)
            # Reorder for visual display
            fixed = get_display(reshaped)
            fixed_lines.append(fixed)
        else:
            fixed_lines.append(line)
    
    return '\n'.join(fixed_lines)


class RichAgentCallback(BaseCallbackHandler):
    """Callback handler for rich terminal output."""

    def __init__(self):
        self.step_count = 0
        self.tools_used = []
        # Track tool calls by run_id for parallel execution
        self._tool_runs: Dict[str, Dict] = {}  # run_id -> {name, start_time}
        # Token usage tracking
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.total_tokens = 0
        self.total_cost = 0.0  # Actual cost from API if available
        # Track tool output sizes (approximate tokens = chars / 4)
        self.tool_output_chars = 0
        self.tool_output_tokens_approx = 0
        # Per-step token tracking
        self.steps_token_history: List[Dict[str, Any]] = []
        # LLM timing - track per run_id to handle overlapping calls
        self._llm_start_times: Dict[str, float] = {}
        # Track tools used per step
        self._current_step_tools: List[str] = []

    def on_llm_start(self, serialized: Dict[str, Any], prompts: List[str], **kwargs):
        self.step_count += 1
        run_id = str(kwargs.get("run_id", self.step_count))
        self._llm_start_times[run_id] = time.time()
        # Reset tools for this step
        self._current_step_tools = []
        console.print(f"\n[bold blue]Step {self.step_count}: Thinking...[/bold blue]")

    def on_llm_end(self, response, **kwargs):
        # Calculate LLM duration using run_id
        run_id = str(kwargs.get("run_id", self.step_count))
        start_time = self._llm_start_times.pop(run_id, 0)
        llm_duration = time.time() - start_time if start_time else 0

        # Track token usage - try multiple locations
        token_usage = None

        # Method 1: llm_output (non-streaming)
        if hasattr(response, 'llm_output') and response.llm_output:
            token_usage = response.llm_output.get('token_usage', {})

        # Method 2: From generation's message usage_metadata (streaming)
        if not token_usage and hasattr(response, 'generations') and response.generations:
            for gen_list in response.generations:
                for gen in gen_list:
                    if hasattr(gen, 'message'):
                        msg = gen.message
                        # Try usage_metadata
                        if hasattr(msg, 'usage_metadata') and msg.usage_metadata:
                            um = msg.usage_metadata
                            token_usage = {
                                'prompt_tokens': um.get('input_tokens', 0),
                                'completion_tokens': um.get('output_tokens', 0),
                                'total_tokens': um.get('total_tokens', 0),
                            }
                            break
                        # Try response_metadata
                        if hasattr(msg, 'response_metadata') and msg.response_metadata:
                            token_usage = msg.response_metadata.get('token_usage', {})
                            break
                if token_usage:
                    break

        # Always track step, even without token data
        prompt_tok = token_usage.get('prompt_tokens', 0) if token_usage else 0
        completion_tok = token_usage.get('completion_tokens', 0) if token_usage else 0
        total_tok = token_usage.get('total_tokens', 0) if token_usage else 0
        cost = token_usage.get('cost', 0.0) if token_usage else 0.0

        if token_usage:
            self.total_prompt_tokens += prompt_tok
            self.total_completion_tokens += completion_tok
            self.total_tokens += total_tok
            self.total_cost += cost

        # Track per-step with duration and tools (tools filled in later)
        self.steps_token_history.append({
            'step': self.step_count,
            'prompt_tokens': prompt_tok,
            'completion_tokens': completion_tok,
            'total_tokens': total_tok,
            'cost': cost,
            'llm_duration': llm_duration,
            'tool_duration': 0.0,  # Added in on_tool_end
            'tool_output_tokens': 0,  # Added in on_tool_end
            'tools': [],  # Will be filled after tools execute
        })

        # Show per-step token usage with duration
        if token_usage:
            console.print(f"[dim]  Tokens: {prompt_tok:,} prompt + {completion_tok:,} completion = {total_tok:,} total | {llm_duration:.2f}s[/dim]")
        else:
            console.print(f"[dim]  Completed in {llm_duration:.2f}s[/dim]")

        # Extract the response text (agent's thinking/reasoning)
        if hasattr(response, 'generations') and response.generations:
            for gen_list in response.generations:
                for gen in gen_list:
                    # Get thinking text
                    text = None
                    if hasattr(gen, 'message') and gen.message:
                        content = gen.message.content
                        if isinstance(content, str) and content.strip():
                            text = content
                        elif isinstance(content, list):
                            # Some models return list of content blocks
                            text_parts = [c.get('text', '') for c in content if isinstance(c, dict) and c.get('type') == 'text']
                            text = '\n'.join(text_parts)
                    elif gen.text:
                        text = gen.text

                    if text and text.strip():
                        console.print(Panel(
                            Markdown(fix_arabic_text(text)),
                            title="[yellow]Thinking[/yellow]",
                            border_style="yellow"
                        ))

    def on_tool_start(self, serialized: Dict[str, Any], input_str: str, **kwargs):
        tool_name = serialized.get("name", "unknown")
        run_id = str(kwargs.get("run_id", ""))

        # Track this tool run with start time
        self._tool_runs[run_id] = {"name": tool_name, "start_time": time.time()}
        self.tools_used.append(tool_name)

        # Associate tool with the last step (the one that requested it)
        if self.steps_token_history:
            self.steps_token_history[-1]['tools'].append(tool_name)

        console.print(f"\n[bold green]Tool: {tool_name}[/bold green]")

        # Pretty print the input
        try:
            input_data = json.loads(input_str) if isinstance(input_str, str) else input_str
            console.print(Panel(
                Syntax(json.dumps(input_data, indent=2), "json", theme="monokai"),
                title="[cyan]Input[/cyan]",
                border_style="cyan"
            ))
        except (json.JSONDecodeError, TypeError):
            console.print(f"  Input: {str(input_str)[:200]}")

    def on_tool_end(self, output, **kwargs):
        run_id = str(kwargs.get("run_id", ""))
        tool_info = self._tool_runs.pop(run_id, {"name": "unknown", "start_time": 0})
        tool_name = tool_info["name"] if isinstance(tool_info, dict) else tool_info
        start_time = tool_info.get("start_time", 0) if isinstance(tool_info, dict) else 0
        tool_duration = time.time() - start_time if start_time else 0

        # Add tool duration to the step that requested it
        if self.steps_token_history:
            self.steps_token_history[-1]['tool_duration'] += tool_duration

        # Handle ToolMessage object or string
        if hasattr(output, 'content'):
            # It's a ToolMessage object - get content directly
            output_str = output.content
        else:
            output_str = str(output)

            # Extract content if it's a ToolMessage-like string representation
            if "content='" in output_str or 'content="' in output_str:
                try:
                    # Match content='...' or content="..." up to the next field
                    match = re.search(r"content=['\"](.+?)['\"](?:\s+(?:name|tool_call_id)=|$)", output_str, re.DOTALL)
                    if match:
                        output_str = match.group(1)
                except Exception:
                    pass

            # Unescape if needed
            if '\\n' in output_str:
                output_str = output_str.replace('\\n', '\n')
            if "\\'" in output_str:
                output_str = output_str.replace("\\'", "'")
            if '\\"' in output_str:
                output_str = output_str.replace('\\"', '"')

        # Track tool output size
        tool_tokens = len(output_str) // 4  # Rough estimate
        self.tool_output_chars += len(output_str)
        self.tool_output_tokens_approx += tool_tokens

        # Add tool output tokens to the step that requested it
        if self.steps_token_history:
            self.steps_token_history[-1]['tool_output_tokens'] += tool_tokens

        console.print(Panel(
            fix_arabic_text(output_str),
            title=f"[green]Result from {tool_name}[/green] [dim]({tool_duration:.2f}s)[/dim]",
            border_style="green"
        ))

    def on_tool_error(self, error: BaseException, **kwargs):
        console.print(Panel(
            str(error),
            title="[red]Tool Error[/red]",
            border_style="red"
        ))

    def on_chain_end(self, outputs: Dict[str, Any], **kwargs):
        if "output" in outputs:
            console.print(Panel(
                Markdown(fix_arabic_text(outputs["output"])),
                title="[bold magenta]Final Answer[/bold magenta]",
                border_style="magenta"
            ))


def print_agent_header(query: str):
    """Print a nice header for the agent run."""
    console.print("\n" + "=" * 60)
    console.print(Panel(
        f"[bold]{fix_arabic_text(query)}[/bold]",
        title="[bold blue]Query[/bold blue]",
        border_style="blue"
    ))
    console.print("=" * 60)


def print_summary(
    steps: int,
    tools_used: List[str],
    duration: float,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int = 0,
    actual_cost: float = 0.0,
    tool_output_chars: int = 0,
    tool_output_tokens: int = 0,
    steps_token_history: List[Dict] = None
):
    """Print a combined summary table."""
    console.print("\n")

    # Combined table
    table = Table(title="Run Summary", show_header=True, header_style="bold")
    table.add_column("Step", style="cyan", justify="right")
    table.add_column("Tools", style="green")
    table.add_column("Tokens", justify="right")
    table.add_column("LLM Time", style="blue", justify="right")
    table.add_column("Tool Time", style="blue", justify="right")
    table.add_column("Total Time", style="blue", justify="right")

    # Track totals for time columns
    total_llm_time = 0.0
    total_tool_time = 0.0

    # Per-step rows
    if steps_token_history:
        for entry in steps_token_history:
            llm_time = entry.get('llm_duration', 0)
            tool_time = entry.get('tool_duration', 0)
            step_total = llm_time + tool_time
            total_llm_time += llm_time
            total_tool_time += tool_time

            step_tools = entry.get('tools', [])
            tools_str = ", ".join(step_tools) if step_tools else "-"
            table.add_row(
                str(entry['step']),
                tools_str,
                f"{entry['total_tokens']:,}",
                f"{llm_time:.1f}s",
                f"{tool_time:.1f}s" if tool_time > 0 else "-",
                f"{step_total:.1f}s"
            )

        # Add separator
        table.add_row("─" * 4, "─" * 12, "─" * 8, "─" * 5, "─" * 5, "─" * 6)

    # Estimate cost if not provided
    if actual_cost > 0:
        cost = actual_cost
    else:
        cost = (prompt_tokens * 0.003 + completion_tokens * 0.015) / 1000

    final_ctx = steps_token_history[-1]['total_tokens'] if steps_token_history else 0

    # Totals row
    table.add_row(
        f"[bold]Total[/bold]",
        f"[dim]{len(set(tools_used))} unique[/dim]",
        f"[bold]{final_ctx:,}[/bold]",
        f"[bold]{total_llm_time:.1f}s[/bold]",
        f"[bold]{total_tool_time:.1f}s[/bold]",
        f"[bold]{duration:.1f}s[/bold]"
    )

    # Add cost as footer row
    table.add_row(
        "",
        "",
        f"[dim]${cost:.4f}[/dim]",
        "",
        "",
        ""
    )

    console.print(table)
