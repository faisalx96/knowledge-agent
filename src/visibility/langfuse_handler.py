"""
Langfuse integration for detailed tracing.

Set these environment variables:
    LANGFUSE_PUBLIC_KEY=pk-...
    LANGFUSE_SECRET_KEY=sk-...
    LANGFUSE_HOST=https://cloud.langfuse.com (optional)

Get keys from: https://cloud.langfuse.com
"""
import os

from langfuse.langchain import CallbackHandler


def get_langfuse_handler() -> CallbackHandler:
    """
    Get Langfuse callback handler.

    Reads from environment variables:
    - LANGFUSE_PUBLIC_KEY
    - LANGFUSE_SECRET_KEY
    - LANGFUSE_HOST (optional)

    Raises:
        ValueError: If Langfuse credentials are not configured
    """
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY")

    if not public_key or not secret_key:
        raise ValueError(
            "Langfuse is required. Set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY "
            "environment variables."
        )

    return CallbackHandler()
