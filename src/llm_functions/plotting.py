import os
from google import genai
from google.genai.types import GenerateContentConfig, FunctionDeclaration, Tool  
from src.config.config import config
from src.prompts.generation_prompts import PLOT_GENERATION_SYSTEM_PROMPT
from src.logging.logger import logger

plots_dir = config.plots['plots_directory']
os.makedirs(plots_dir, exist_ok=True)

def plot_generation(
    client: genai.Client,
    ddl_schema: str,
    user_query: str,
) -> str:
    """
    Generate Python plotting code using LLM based on user query and DDL schema.
    
    Args:
        client: Gemini client instance
        ddl_schema: DDL schema string
        user_query: User's natural language visualization request
    Returns:
        Generated Python plotting code string
    """
    prompt = f"""DDL Schema:
```sql
{ddl_schema}
```

User request: {user_query}
"""
    try:
        response = client.models.generate_content(
            model=config.model['name'],
            contents=prompt,
            config=GenerateContentConfig(
                temperature=0.5,  # Moderate temperature for creative plotting code
                max_output_tokens=2000,
                system_instruction=PLOT_GENERATION_SYSTEM_PROMPT
            )
        )

        plot_code = response.text.strip()

       # Extract code from markdown if present
        if "```python" in plot_code:
            plot_code = plot_code.split("```python")[1].split("```")[0].strip()
        elif "```" in plot_code:
            plot_code = plot_code.split("```")[1].split("```")[0].strip()
        
        return plot_code
    
    except Exception as e:
        logger.info(f"Error generating plot code: {e}")
        return None

plot_generation_declaration = FunctionDeclaration(
    name="plot_generation",
    description="Generate Python plotting code based on DDL schema and user request.",
    parameters={
        "type": "object",
        "properties": {
            "ddl_schema": {
                "type": "string",
                "description": "The DDL schema of the database."
            },
            "user_query": {
                "type": "string",
                "description": "The user's natural language visualization request."
            }
        },
        "required": ["ddl_schema", "user_query"]
    }
)

plot_generation_tool = Tool(function_declarations=[plot_generation_declaration], name="plot_generation")
