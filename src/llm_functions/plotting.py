import os
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd
from datetime import datetime
from typing import Optional
from google import genai
from google.genai.types import GenerateContentConfig, FunctionDeclaration, Tool, FinishReason 

from src.config.config import config
from src.config.safety_settings import SAFETY_SETTINGS
from src.prompts.chat_prompts import PLOT_GENERATION_SYSTEM_PROMPT
from src.logging.logger import logger
from src.database.sql_client import SQLClient
from src.tracing.langfuse_client import trace_llm

plots_dir = config.plots['plots_directory']
os.makedirs(plots_dir, exist_ok=True)

@trace_llm("plot_generation")
def plot_generation(
    client: genai.Client,
    ddl_schema: str,
    user_query: str,
    sql_client: SQLClient
) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Generate and execute plotting code to create visualizations.
    
    This function:
    1. Generates SQL query to fetch data needed for the plot
    2. Generates Python plotting code using Seaborn/Matplotlib
    3. Executes the plotting code
    4. Saves the plot as an image
    
    Args:
        client (genai.Client): Gemini client instance
        ddl_schema (str): DDL schema string (provided by code, not LLM)
        user_query (str): User's natural language visualization request
        sql_client (SQLClient): SQL client for database operations

    Returns:
        Tuple of (plot_path, plot_code, error):
        - If successful: (path_to_image, code_string, None)
        - If failed: (None, None, error_message)
    """
    
    try:
        # Step 1: Generate SQL query to get data for plotting
        logger.info("Generating SQL query for plot data...")
        sql_query = _generate_plot_sql(
            client=client,
            ddl_schema=ddl_schema,
            user_query=user_query
        )
        
        if sql_query is None:
            return None, None, "Failed to generate SQL query for plot"
        
        logger.info(f"Generated SQL for plot: {sql_query}")
        
        # Step 2: Execute SQL query to get DataFrame
        df, error = sql_client.execute(sql_query)
        
        if error is not None:
            return None, None, f"SQL execution failed: {error}"
        
        if df is None or df.empty:
            return None, None, "Query returned no data for plotting"
        
        logger.info(f"Retrieved {len(df)} rows for plotting")
        
        # Step 3: Generate plotting code
        logger.info("Generating plotting code...")
        plot_code = _generate_plot_code(
            client=client,
            ddl_schema=ddl_schema,
            user_query=user_query,
            df=df
        )
        
        if plot_code is None:
            return None, None, "Failed to generate plotting code"
        
        logger.info("Plotting code generated successfully")
        
        # Step 4: Execute plotting code
        plot_path = _execute_plot_code(plot_code, df)
        
        if plot_path is None:
            return None, plot_code, "Failed to execute plotting code"
        
        logger.info(f"✅ Plot saved to: {plot_path}")
        return plot_path, plot_code, None
    
    except Exception as e:
        error_msg = f"Error in plot generation: {str(e)}"
        logger.error(error_msg)
        return None, None, error_msg

def _generate_plot_sql(
    client: genai.Client,
    ddl_schema: str,
    user_query: str
) -> Optional[str]:
    """
    Generate SQL query to fetch data needed for the plot.
    Args:
        client (genai.Client): Gemini client instance
        ddl_schema (str): DDL schema string
        user_query (str): User's natural language visualization request
    Returns:
        Generated SQL query string or None if generation failed
    """
    prompt = f"""DDL Schema:
```sql
{ddl_schema}
```

User wants to create this visualization: {user_query}

Generate a SQL query that fetches the appropriate data for this visualization.
The query should return data in a format suitable for plotting.

Output ONLY the SQL query without any markdown formatting or explanations.
"""
    
    try:
        response = client.models.generate_content(
            model=config.model['name'],
            contents=prompt,
            config=GenerateContentConfig(
                temperature=0.3,
                max_output_tokens=2000,
                system_instruction="You are an expert SQL query generator. Generate only valid PostgreSQL queries.",
                safety_settings=SAFETY_SETTINGS
            )
        )
        
        if response.candidates[0].finish_reason == FinishReason.SAFETY:
            logger.warning("Response blocked by safety settings")
            return None, False, "Response blocked by safety settings", None
        
        sql_query = response.text.strip()
        
        # Remove markdown code blocks if present
        if sql_query.startswith("```sql"):
            sql_query = sql_query.replace("```sql", "").replace("```", "").strip()
        elif sql_query.startswith("```"):
            sql_query = sql_query.replace("```", "").strip()
        
        return sql_query
    
    except Exception as e:
        logger.error(f"Error generating SQL for plot: {e}")
        return None

def _generate_plot_code(
    client: genai.Client,
    ddl_schema: str,
    user_query: str,
    df: pd.DataFrame
) -> Optional[str]:
    """
    Generate Python plotting code using Seaborn/Matplotlib.
    Args:
        client (genai.Client): Gemini client instance
        ddl_schema (str): DDL schema string
        user_query (str): User's natural language visualization request
        df: DataFrame with the data
    Returns:
        Generated Python code string or None if generation failed
    """
    # Get sample of data structure
    data_info = f"""
DataFrame shape: {df.shape}
Columns: {list(df.columns)}
Data types: {df.dtypes.to_dict()}
First few rows:
{df.head(3).to_string()}
"""
    
    prompt = f"""DDL Schema:
```sql
{ddl_schema}
```

User request: {user_query}

Available data:
{data_info}

Generate Python code using Seaborn and Matplotlib to create the requested visualization.
A DataFrame named 'df' is already available with the data shown above.
"""
    
    try:
        response = client.models.generate_content(
            model=config.model['name'],
            contents=prompt,
            config=GenerateContentConfig(
                temperature=0.5,
                max_output_tokens=2000,
                system_instruction=PLOT_GENERATION_SYSTEM_PROMPT,
                safety_settings=SAFETY_SETTINGS
            )
        )

        if response.candidates[0].finish_reason == FinishReason.SAFETY:
            logger.warning("Response blocked by safety settings")
            return None

        plot_code = response.text.strip()
        
        # Extract code from markdown if present
        if "```python" in plot_code:
            plot_code = plot_code.split("```python")[1].split("```")[0].strip()
        elif "```" in plot_code:
            plot_code = plot_code.split("```")[1].split("```")[0].strip()
        
        return plot_code
    
    except Exception as e:
        logger.error(f"Error generating plot code: {e}")
        return None

def _execute_plot_code(plot_code: str, df: pd.DataFrame) -> Optional[str]:
    """
    Execute the plotting code and save the plot as an image.
    
    Args:
        plot_code (str): Python code string to execute
        df (pd.DataFrame): DataFrame with the data
    
    Returns:
        Path to saved plot image or None if execution failed
    """
    try:
        # Create a safe execution environment
        exec_globals = {
            'df': df,
            'plt': plt,
            'sns': sns,
            'pd': pd
        }
        
        # Execute the plotting code
        exec(plot_code, exec_globals)
        
        # Generate unique filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        plot_filename = f"plot_{timestamp}.png"
        plot_path = os.path.join(plots_dir, plot_filename)
        
        # Save the figure
        plt.savefig(plot_path, dpi=300, bbox_inches='tight')
        plt.close('all')  # Close all figures to free memory
        
        return plot_path
    
    except Exception as e:
        logger.error(f"Error executing plot code: {e}")
        plt.close('all')  # Clean up on error
        return None


# Function declaration for the main LLM
plot_generation_declaration = FunctionDeclaration(
    name="plot_generation",
    description="Generate data visualizations based on the user's request. Creates charts, graphs, and plots using the database data.",
    parameters={
        "type": "object",
        "properties": {
            "user_query": {
                "type": "string",
                "description": "The user's natural language visualization request (e.g., 'show me a bar chart of sales by region')."
            }
        },
        "required": ["user_query"]
    }
)

plot_generation_tool = Tool(
    function_declarations=[plot_generation_declaration]
)