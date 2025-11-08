from typing import Optional
import pandas as pd
from google import genai
from google.genai.types import GenerateContentConfig, FunctionDeclaration, Tool, FinishReason

from src.config.config import config
from src.config.safety_settings import SAFETY_SETTINGS
from src.llm_functions.response_postprocessing import extract_from_markdown
from src.prompts.prompt_loader import prompt_loader
from src.logging.logger import logger
from src.database.sql_client import SQLClient
from src.tracing.langfuse_client import trace_llm

@trace_llm("sql_generation")
def sql_generation(
    client: genai.Client,
    sql_client: SQLClient,
    ddl_schema: str,
    user_query: str,
    max_retries: int
) -> tuple[Optional[str], Optional[pd.DataFrame], Optional[str]]:
    """
    Generate and execute SQL query with automatic error correction.
    
    This function implements a retry loop that:
    1. Generates SQL query using LLM
    2. Executes query against database
    3. If error occurs, feeds error back to LLM to fix
    4. Repeats until success or max retries reached
    
    Args:
        client (genai.Client): Gemini client instance
        sql_client (SQLClient): SQL client for database operations
        ddl_schema (str): DDL schema string (provided by code, not LLM)
        user_query (str): User's natural language question
        max_retries (int): Maximum number of retry attempts
    
    Returns:
        Tuple of (sql_query, result_df, error):
        - If successful: (sql_query_string, DataFrame, None)
        - If failed: (last_sql_query, None, error_message)
    """
    
    error = "first run"  # Initialize to trigger first attempt
    sql_query = None
    attempt = 0
    
    while error is not None and attempt < max_retries:
        attempt += 1
        logger.info(f"SQL Generation Attempt {attempt}/{max_retries}")
        
        # Generate SQL query using LLM
        sql_query = _generate_sql_query(
            client=client,
            ddl_schema=ddl_schema,
            user_query=user_query,
            error=error if error != "first run" else None
        )
        
        if sql_query is None:
            error = "Failed to generate SQL query from LLM"
            logger.error(error)
            continue
        
        logger.debug(f"Generated SQL: {sql_query}")
        
        # Execute SQL query
        result_df, error = sql_client.execute(sql_query)
        
        if error is None:
            # Success!
            logger.info(f"SQL executed successfully on attempt {attempt}")
            return sql_query, result_df, None
        else:
            # Error occurred, will retry with error feedback
            logger.error(f"SQL execution failed: {error}")
    
    # Max retries reached without success
    logger.error(f"Failed to generate valid SQL after {max_retries} attempts")
    return sql_query, None, error

def _generate_sql_query(
    client: genai.Client,
    ddl_schema: str,
    user_query: str,
    error: Optional[str] = None
) -> Optional[str]:
    """
    Internal function to generate SQL query using LLM.
    
    Args:
        client (genai.Client): Gemini client instance
        ddl_schema (str): DDL schema string
        user_query (str): User's natural language question
        error (str): Previous error message if any
    
    Returns:
        Generated SQL query string or None if generation failed
    """
    prompt = prompt_loader.get_chat_sql_initial_prompt(
        ddl_schema=ddl_schema,
        user_query=user_query
    )
    
    if error:
        prompt += prompt_loader.get_chat_sql_error_response_prompt(error=error)
    
    try:
        response = client.models.generate_content(
            model=config.model['name'],
            contents=prompt,
            config=GenerateContentConfig(
                temperature=config.sql.get('temperature', 0.3),  
                max_output_tokens=config.sql.get('max_tokens', 2000),
                system_instruction=prompt_loader.get_chat_sql_generation_system_prompt(),
                safety_settings=SAFETY_SETTINGS
            )
        )

        if response.candidates[0].finish_reason == FinishReason.SAFETY:
            logger.warning("SQL generation blocked by safety settings")
            return None
        
        sql_query = response.text.strip()
        
        # Remove markdown code blocks if present
        sql_query = extract_from_markdown(sql_query, language='sql')
        
        return sql_query
    
    except Exception as e:
        logger.error(f"Error generating SQL: {e}")
        return None


# Function declaration for the main LLM
generate_sql_query_declaration = FunctionDeclaration(
    name="sql_generation",
    description="Generate and execute SQL queries to answer questions about the database. The function will automatically retry if there are SQL errors.",
    parameters={
        "type": "object",
        "properties": {
            "user_query": {
                "type": "string",
                "description": "The user's natural language question about the data."
            }
        },
        "required": ["user_query"]
    }
)

generate_sql_query_tool = Tool(
    function_declarations=[generate_sql_query_declaration]
)