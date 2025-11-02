from typing import Optional, Tuple
import pandas as pd
from google import genai
from google.genai.types import GenerateContentConfig, FunctionDeclaration, Tool  
from src.config.config import config
from src.prompts.chat_prompts import SQL_GENERATION_SYSTEM_PROMPT
from src.logging.logger import logger
from src.database.sql_client import SQLClient


def sql_generation(
    client: genai.Client,
    sql_client: SQLClient,
    ddl_schema: str,
    user_query: str,
    max_retries: int = 5
) -> Tuple[Optional[str], Optional[pd.DataFrame], Optional[str]]:
    """
    Generate and execute SQL query with automatic error correction.
    
    This function implements a retry loop that:
    1. Generates SQL query using LLM
    2. Executes query against database
    3. If error occurs, feeds error back to LLM to fix
    4. Repeats until success or max retries reached
    
    Args:
        client: Gemini client instance
        sql_client: SQL client for database operations
        ddl_schema: DDL schema string (provided by code, not LLM)
        user_query: User's natural language question
        max_retries: Maximum number of retry attempts
    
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
            logger.info(error)
            continue
        
        logger.info(f"Generated SQL: {sql_query}")
        
        # Execute SQL query
        result_df, error = sql_client.execute(sql_query)
        
        if error is None:
            # Success!
            logger.info(f"✅ SQL executed successfully on attempt {attempt}")
            return sql_query, result_df, None
        else:
            # Error occurred, will retry with error feedback
            logger.info(f"❌ SQL execution failed: {error}")
    
    # Max retries reached without success
    logger.info(f"Failed to generate valid SQL after {max_retries} attempts")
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
        client: Gemini client instance
        ddl_schema: DDL schema string
        user_query: User's natural language question
        error: Previous error message if any
    
    Returns:
        Generated SQL query string or None if generation failed
    """
    prompt = f"""DDL Schema:
```sql
{ddl_schema}
```

User Question: {user_query}
"""
    
    if error:
        prompt += f"""

Previous attempt failed with error: {error}

Please fix the SQL query to address this error."""
    
    try:
        response = client.models.generate_content(
            model=config.model['name'],
            contents=prompt,
            config=GenerateContentConfig(
                temperature=0.3,  # Lower temperature for more deterministic SQL
                max_output_tokens=2000,
                system_instruction=SQL_GENERATION_SYSTEM_PROMPT
            )
        )
        
        sql_query = response.text.strip()
        
        # Remove markdown code blocks if present
        if sql_query.startswith("```sql"):
            sql_query = sql_query.replace("```sql", "").replace("```", "").strip()
        elif sql_query.startswith("```"):
            sql_query = sql_query.replace("```", "").strip()
        
        return sql_query
    
    except Exception as e:
        logger.info(f"Error generating SQL: {e}")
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
    function_declarations=[generate_sql_query_declaration], 
    name="sql_generation"
)