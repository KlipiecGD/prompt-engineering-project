from typing import Optional
from google import genai
from google.genai.types import GenerateContentConfig, FunctionDeclaration, Tool  
from src.config.config import config
from src.prompts.generation_prompts import SQL_GENERATION_SYSTEM_PROMPT
from src.logging.logger import logger


def sql_generation(
    client: genai.Client,
    ddl_schema: str,
    user_query: str,
    error: Optional[str] = None
) -> str:
    """
    Generate SQL query using LLM based on user query and DDL schema.
    
    Args:
        client: Gemini client instance
        ddl_schema: DDL schema string
        user_query: User's natural language question
        error: Previous error message if any
    
    Returns:
        Generated SQL query string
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
    
generate_sql_query_declaration = FunctionDeclaration(
    name="sql_generation",
    description="Generate SQL query based on DDL schema and user question.",
    parameters={
        "type": "object",
        "properties": {
            "ddl_schema": {
                "type": "string",
                "description": "The DDL schema of the database."
            },
            "user_query": {
                "type": "string",
                "description": "The user's natural language question."
            },
            "error": {
                "type": "string",
                "description": "Previous error message if any.",
                "nullable": True
            }
        },
        "required": ["ddl_schema", "user_query"]
    }
)

generate_sql_query_tool = Tool(function_declarations=[generate_sql_query_declaration], name="sql_generation")
