import json
from google import genai
from google.genai.types import FunctionDeclaration, Tool, GenerateContentConfig
from typing import Any, Generator

from src.config.config import config
from src.prompts.chat_prompts import CHAT_SYSTEM_PROMPT
from src.llm_functions.query import sql_generation_declaration, sql_generation, generate_sql_query_tool
from src.llm_functions.plotting import plot_generation_declaration, plot_generation, plot_generation_tool
from src.logging.logger import logger
from src.database.sql_client import SQLClient

tools = [
    generate_sql_query_tool,
    plot_generation_tool
]

def handle_chat_message(
        client: genai.Client,
        sql_client: SQLClient,
        ddl_schema: str,
        messages: list[dict[str, Any]],
        temperature: float = 0.7,
        max_tokens: int = 4000
) -> Generator[dict[str, Any], None, None]:
    """
    Handle a chat message with streaming response and function calling.
    
    Args:
        client: Gemini client instance
        sql_client: SQL client for database operations
        ddl_schema: DDL schema string
        messages: Conversation history
        temperature: Generation temperature
        max_tokens: Maximum output tokens
    
    Yields:
        Dictionary with response chunks:
        - type: 'text', 'function_call', 'function_response', 'error'
        - content: The actual content
        - function_name: Name of function being called (if applicable)
    """

    max_iterations = 10
    iteration = 0

    initial_prompt = f"""You have access to a database with the following schema:

```sql
{ddl_schema}
```

The user will ask questions about this data. Use the sql_generation and plot_generation tools to help answer their questions."""
    while iteration < max_iterations:
        iteration += 1
        logger.info((f"\n=== Chat Iteration {iteration}/{max_iterations} ==="))
        response = client.models.generate_content(
                model=config.model['name'],
                contents=initial_prompt,
                config=GenerateContentConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                    tools=tools,
                    system_instruction=CHAT_SYSTEM_PROMPT
                )
            )
        if response.candidates[0].content.parts[0].function_call:
                function_call = response.candidates[0].content.parts[0].function_call
                function_name = function_call.name

                logger.info(f"📞 LLM calling function: {function_name}")

                yield {
                    "type": "function_call",
                    "function_name": function_name,
                    "content": f"Calling function: {function_name} ... "
                }

                function_response = None
                error = None

                if function_name == "sql_generation":
                    user_query = function_call.args.get("user_query", "")
                    
                    function_response = sql_generation(
                        client,
                        ddl_schema,
                        user_query,
                        error=error
                    )

                
                elif function_name == "plot_generation":
                    function_response = plot_generation(
                        client,
                        ddl_schema,
                        user_query
                    )

                
