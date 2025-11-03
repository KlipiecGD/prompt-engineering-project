import json
import traceback
from google import genai
from google.genai.types import GenerateContentConfig, Content, Part
from typing import Any, Generator
import pandas as pd

from src.config.config import config
from src.config.safety_settings import SAFETY_SETTINGS
from src.prompts.chat_prompts import CHAT_SYSTEM_PROMPT
from src.llm_functions.query import sql_generation, generate_sql_query_tool
from src.llm_functions.plotting import plot_generation, plot_generation_tool
from src.logging.logger import logger
from src.database.sql_client import SQLClient
from src.tracing.langfuse_client import trace_llm

tools = [
    generate_sql_query_tool,
    plot_generation_tool
]

@trace_llm("chat_message_handling")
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
        client (genai.Client): Gemini client instance
        sql_client (SQLClient): SQL client for database operations
        ddl_schema (str): DDL schema string
        messages (list[dict[str, Any]]): Conversation history (list of dicts with 'role' and 'content')
        temperature (float): Generation temperature
        max_tokens (int): Maximum output tokens
    
    Yields:
        Dictionary with response chunks:
        - type: 'text', 'function_call', 'function_response', 'error', 'complete'
        - content: The actual content
        - function_name: Name of function being called (if applicable)
        - sql_query: The generated SQL query (if applicable)
        - result_df: Query results as DataFrame (if applicable)
        - plot_path: Path to saved plot image (if applicable)
    """

    max_iterations = 10
    iteration = 0
    tool_was_called_successfully = False  # Track if a tool was called successfully

    # Convert messages to Gemini format
    gemini_messages = []
    
    # Add system context as first user message
    system_context = f"""You have access to a database with the following schema:

```sql
{ddl_schema}
```

Use the sql_generation tool to query data or plot_generation tool to create visualizations. 

IMPORTANT: After calling a tool, DO NOT provide additional text responses. The query results or plot will speak for themselves."""
    
    # Build conversation history
    for msg in messages:
        role = "user" if msg["role"] == "user" else "model"
        gemini_messages.append(Content(role=role, parts=[Part(text=msg["content"])]))
    
    while iteration < max_iterations:
        iteration += 1
        logger.info(f"\n=== Chat Iteration {iteration}/{max_iterations} ===")
        
        try:
            response = client.models.generate_content(
                model=config.model['name'],
                contents=gemini_messages,
                config=GenerateContentConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                    tools=tools,
                    system_instruction=CHAT_SYSTEM_PROMPT + "\n\n" + system_context,
                    safety_settings=SAFETY_SETTINGS
                )
            )
            
            # Check if response has function call
            if response.candidates[0].content.parts[0].function_call:
                function_call = response.candidates[0].content.parts[0].function_call
                function_name = function_call.name
                
                logger.info(f"📞 LLM calling function: {function_name}")
                
                yield {
                    "type": "function_call",
                    "function_name": function_name,
                    "content": f"Calling function: {function_name}..."
                }
                
                function_response = None
                error_occurred = False
                
                try:
                    if function_name == "sql_generation":
                        user_query = function_call.args.get("user_query", "")
                        
                        # Call sql_generation which handles retries internally
                        sql_query, result_df, final_error = sql_generation(
                            client=client,
                            sql_client=sql_client,
                            ddl_schema=ddl_schema,
                            user_query=user_query
                        )
                        
                        if result_df is not None and final_error is None:
                            # Success - DataFrame already has JSON-serializable types from sql_client
                            tool_was_called_successfully = True
                            
                            yield {
                                "type": "function_response",
                                "function_name": function_name,
                                "sql_query": sql_query,
                                "result_df": result_df,
                                "content": f"Query executed successfully. Retrieved {len(result_df)} rows."
                            }
                            
                            # Sample data is already JSON-serializable (converted by sql_client)
                            sample_data = result_df.head(5).to_dict('records')
                            
                            function_response = {
                                "success": True,
                                "sql_query": sql_query,
                                "rows_returned": len(result_df),
                                "columns": list(result_df.columns),
                                "sample_data": sample_data
                            }
                        else:
                            # Failed after retries
                            error_occurred = True
                            yield {
                                "type": "error",
                                "function_name": function_name,
                                "content": f"Failed to generate valid SQL query: {final_error}"
                            }
                            
                            function_response = {
                                "success": False,
                                "error": final_error
                            }
                    
                    elif function_name == "plot_generation":
                        user_query = function_call.args.get("user_query", "")
                        
                        # Call plot_generation
                        plot_path, plot_code, error = plot_generation(
                            client=client,
                            ddl_schema=ddl_schema,
                            user_query=user_query,
                            sql_client=sql_client
                        )
                        
                        if plot_path and error is None:
                            # Success
                            tool_was_called_successfully = True
                            
                            yield {
                                "type": "function_response",
                                "function_name": function_name,
                                "plot_path": plot_path,
                                "content": f"Plot generated successfully and saved to {plot_path}"
                            }
                            
                            function_response = {
                                "success": True,
                                "plot_path": plot_path,
                                "plot_code": plot_code
                            }
                        else:
                            # Failed
                            error_occurred = True
                            yield {
                                "type": "error",
                                "function_name": function_name,
                                "content": f"Failed to generate plot: {error}"
                            }
                            
                            function_response = {
                                "success": False,
                                "error": error
                            }
                    
                    else:
                        error_occurred = True
                        yield {
                            "type": "error",
                            "content": f"Unknown function: {function_name}"
                        }
                        function_response = {"success": False, "error": f"Unknown function: {function_name}"}
                
                except Exception as e:
                    error_occurred = True
                    error_msg = f"Error executing {function_name}: {str(e)}\n{traceback.format_exc()}"
                    logger.info(error_msg)
                    
                    yield {
                        "type": "error",
                        "function_name": function_name,
                        "content": error_msg
                    }
                    
                    function_response = {
                        "success": False,
                        "error": str(e)
                    }
                
                # Add function response to conversation history
                gemini_messages.append(response.candidates[0].content)
                gemini_messages.append(
                    Content(
                        role="user",
                        parts=[Part(function_response={"name": function_name, "response": function_response})]
                    )
                )
                
                # If error occurred, let LLM respond to user about the error
                if error_occurred:
                    # Let loop continue so LLM can generate a text response
                    continue
                
                # If tool was successful, stop here - no text response needed
                if tool_was_called_successfully:
                    yield {
                        "type": "complete"
                    }
                    break
                
            else:
                # No function call - LLM is providing text response
                text_response = response.text
                
                # Stream the text response
                yield {
                    "type": "text",
                    "content": text_response
                }
                
                # Add to conversation history
                gemini_messages.append(response.candidates[0].content)
                
                # Mark as complete
                yield {
                    "type": "complete"
                }
                break
        
        except Exception as e:
            error_msg = f"Error in chat iteration: {str(e)}\n{traceback.format_exc()}"
            logger.info(error_msg)
            
            yield {
                "type": "error",
                "content": error_msg
            }
            break
    
    # If we hit max iterations
    if iteration >= max_iterations:
        yield {
            "type": "error",
            "content": "Maximum iterations reached. Please try rephrasing your question."
        }