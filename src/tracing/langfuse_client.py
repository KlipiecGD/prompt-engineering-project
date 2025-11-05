import os
from typing import Optional
from langfuse import Langfuse, observe
from dotenv import load_dotenv

from src.logging.logger import logger

load_dotenv()

# Initialize Langfuse client
_langfuse_client = None

def get_langfuse() -> Optional[Langfuse]:
    """
    Get or create Langfuse client instance.
    
    Returns:
        Langfuse client instance or None if credentials not configured
    """
    global _langfuse_client
    
    if _langfuse_client is not None:
        return _langfuse_client
    
    # Check if credentials are available
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY")
    host = os.getenv("LANGFUSE_HOST")
    
    if not public_key or not secret_key:
        logger.warning("Langfuse credentials not found. Tracing disabled.")
        return None
    
    try:
        _langfuse_client = Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            host=host,
            timeout=20
        )
        logger.info("Langfuse initialized successfully")
        return _langfuse_client
    except Exception as e:
        logger.error(f"Failed to initialize Langfuse: {e}")
        return None


def is_langfuse_enabled() -> bool:
    """Check if Langfuse is enabled and configured."""
    return get_langfuse() is not None


# Decorator for automatic tracing
def trace_llm(name: str = None) -> callable:
    """
    Decorator to automatically trace LLM functions.
    Args:
        name (str): Optional name for the traced function. If not provided, function name is used.
    Returns:
        Decorated function with tracing if Langfuse is enabled.
    
    Usage:
        @trace_llm("function_name")
        def my_function(...):
            ...
    """
    def decorator(func):
        if is_langfuse_enabled():
            return observe(name=name or func.__name__)(func)
        else:
            # If Langfuse not enabled, return original function
            return func
    return decorator
