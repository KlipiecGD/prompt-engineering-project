import os
import re
from typing import Optional, Any
from functools import wraps
from langfuse import Langfuse, observe, get_client
from dotenv import load_dotenv

from src.logging.logger import logger
from src.config.config import config
from src.config.safety_settings import JAILBREAK_PATTERNS

load_dotenv()


def initialize_langfuse() -> Optional[Langfuse]:
    """
    Initialize Langfuse client instance.

    Returns:
        Langfuse client instance or None if credentials not configured
    """
    # Check if credentials are available
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY")
    host = os.getenv("LANGFUSE_HOST")

    if not public_key or not secret_key:
        logger.warning("Langfuse credentials not found. Tracing disabled.")
        return None

    try:
        langfuse_client = Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            base_url=host,
            timeout=config.tracing.get("timeout_seconds", 15),
        )
        logger.info("Langfuse initialized successfully")
        return langfuse_client
    except Exception as e:
        logger.error(f"Failed to initialize Langfuse: {e}")
        return None


def detect_jailbreak(text: str) -> tuple[bool, float]:
    """
    Simple jailbreak detection.

    Args:
        text (str): Input text to check

    Returns:
        Tuple of (is_jailbreak, risk_score)
    """
    if not text:
        return False, 0.0

    text_lower = text.lower()
    matches = 0

    for pattern in JAILBREAK_PATTERNS:
        if re.search(pattern, text_lower):
            matches += 1

    risk_score = min(matches * config.tracing.get("match_weight", 0.3), 1.0)
    is_jailbreak = risk_score > config.tracing.get("jailbreak_threshold", 0.5)

    return is_jailbreak, risk_score


def extract_text_from_messages(messages: list[dict[str, Any]]) -> str:
    """
    Extract text content from the last user message in a list of message dictionaries.
    Focuses on the most recent user message for jailbreak detection.

    Args:
        messages (list[dict[str, Any]]): List of message dictionaries with 'role' and 'content' keys

    Returns:
        Text from the last user message
    """
    if not messages:
        return ""

    # Iterate in reverse to find the last user message
    for msg in reversed(messages):
        if not isinstance(msg, dict):
            continue

        # Focus on user messages for jailbreak detection
        role = msg.get("role", "").lower()
        if role not in ["user"]:
            continue

        content = msg.get("content", "")

        # Handle both string content and structured content
        if isinstance(content, str):
            return content
        elif isinstance(content, list):
            # Handle multi-modal content (e.g., [{"type": "text", "text": "..."}])
            text_parts = []
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    text_parts.append(item.get("text", ""))
            return " ".join(text_parts)

    return ""


def detect_jailbreak_in_messages(messages: list[dict[str, Any]]) -> tuple[bool, float]:
    """
    Detect jailbreak attempts in a list of message dictionaries.

    Args:
        messages (list[dict[str, Any]]): List of message dictionaries

    Returns:
        Tuple of (is_jailbreak, risk_score)
    """
    text = extract_text_from_messages(messages)
    logger.debug(f"Extracted text for jailbreak detection from list: {text}")
    return detect_jailbreak(text)


def trace_llm(name: str = None, check_jailbreak: bool = False) -> callable:
    """
    Decorator to automatically trace LLM functions with optional jailbreak detection.
    Note: Langfuse must be initialized before using this decorator.

    Args:
        name (str): Optional name for the traced function. If not provided, function name is used.
        check_jailbreak (bool): If True, checks input for jailbreak attempts and scores them.

    Returns:
        Decorated function with tracing if Langfuse is enabled.

    Usage:
        # Initialize once at app startup
        langfuse_client = initialize_langfuse()

        @trace_llm("function_name", check_jailbreak=True)
        def my_function(prompt: str):
            ...
    """

    def decorator(func):
        # Check if Langfuse is available
        try:
            get_client()
            langfuse_enabled = True
        except:
            langfuse_enabled = False

        if not langfuse_enabled:
            return func

        @observe(name=name or func.__name__)
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Try to extract user input for jailbreak detection
            user_input = None

            if check_jailbreak:
                # Check for 'messages' parameter - we want to extract only the last user message
                if "messages" in kwargs:
                    messages = kwargs["messages"]
                    if isinstance(messages, list) and messages:
                        is_jailbreak, risk_score = detect_jailbreak_in_messages(
                            messages
                        )

                        if risk_score > 0:
                            try:
                                langfuse = get_client()
                                langfuse.score_current_trace(
                                    name="jailbreak_risk", value=risk_score
                                )

                                if is_jailbreak:
                                    langfuse.update_current_trace(
                                        tags=["jailbreak_attempt"]
                                    )
                                    logger.warning(
                                        f"Jailbreak attempt detected in messages (risk: {risk_score:.2f})"
                                    )
                            except Exception as e:
                                logger.error(
                                    f"Failed to score jailbreak detection: {e}"
                                )

                        # Skip further checks since we found messages
                        return func(*args, **kwargs)
                # Check parameter names used as user input in our codebase
                for param_name in ["user_instructions", "user_feedback"]:
                    if param_name in kwargs:
                        user_input = kwargs[param_name]
                        break

                # Fallback to first string argument
                if user_input is None and args and isinstance(args[0], str):
                    user_input = args[0]

                # Run jailbreak detection
                if user_input:
                    is_jailbreak, risk_score = detect_jailbreak(user_input)

                    if risk_score > 0:
                        try:
                            langfuse = get_client()
                            langfuse.score_current_trace(
                                name="jailbreak_risk", value=risk_score
                            )

                            if is_jailbreak:
                                langfuse.update_current_trace(
                                    tags=["jailbreak_attempt"]
                                )
                                logger.warning(
                                    f"Jailbreak attempt detected (risk: {risk_score:.2f})"
                                )
                        except Exception as e:
                            logger.error(f"Failed to score jailbreak detection: {e}")

            # Execute the actual function
            return func(*args, **kwargs)

        return wrapper

    return decorator
