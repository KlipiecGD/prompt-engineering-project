import json
from google import genai
from google.genai.types import GenerateContentConfig, FinishReason
from typing import Optional

from src.config.config import config
from src.config.safety_settings import SAFETY_SETTINGS
from src.tracing.langfuse_client import trace_llm
from src.prompts.generation_prompts import SYSTEM_PROMPT, create_generation_prompt, create_modification_prompt
from src.logging.logger import logger


@trace_llm(name="generate_synthetic_data")
def generate_synthetic_data(
    client: genai.Client,
    ddl_schema: str,
    user_instructions: str,
    num_rows: int,
    temperature: float,
    max_tokens: int
) -> Optional[dict]:
    """
    Generate synthetic data based on DDL schema.
    
    Args:
        client (genai.Client): Gemini client instance
        ddl_schema (str): DDL schema string
        user_instructions (str): Additional instructions from user
        num_rows (int): Number of rows to generate per table
        temperature (float): Generation temperature
        max_tokens (int): Maximum output tokens
    
    Returns:
        dictionary with table names as keys and list of records as values,
        or None if generation fails
    """
    try:
        prompt = create_generation_prompt(ddl_schema, user_instructions, num_rows)
        
        response = client.models.generate_content(
            model=config.model['name'],
            contents=prompt,
            config=GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                top_p=config.generation['top_p'],
                top_k=config.generation['top_k'],
                response_mime_type="application/json",
                system_instruction=SYSTEM_PROMPT,
                safety_settings=SAFETY_SETTINGS
            )
        )
        # Check if response was blocked by safety settings
        if response.candidates[0].finish_reason == FinishReason.SAFETY:
            logger.warning("Response blocked by safety settings")
            return None
        
        generated_data = json.loads(response.text)
        return generated_data
    
    except json.JSONDecodeError as e:
        logger.error(f"Error parsing JSON response: {e}")
        return None
    except Exception as e:
        logger.error(f"Error generating data: {e}")
        return None

@trace_llm(name="modify_data")
def modify_data(
    client: genai.Client,
    all_tables_data: dict[str, list[dict]],
    ddl_schema: str,
    user_feedback: str,
    temperature: float,
    max_tokens: int
) -> Optional[dict[str, list[dict]]]:
    """
    Modify data based on user feedback. LLM determines which table(s) to modify.
    
    Args:
        client (genai.Client): Gemini client instance
        all_tables_data (dict[str, list[dict]]): dictionary with all table names and their COMPLETE data
        ddl_schema (str): The DDL schema string
        user_feedback (str): User's modification instructions
        temperature (float): Generation temperature
        max_tokens (int): Maximum output tokens
    
    Returns:
        Dictionary with modified table(s) only, or None if modification fails
    """
    try:
        # Calculate approximate token count for input
        data_size = len(json.dumps(all_tables_data))
        
        # If data is too large, warn but proceed
        if data_size > config.limits['max_data_size_chars']:
            print(f"Warning: Large dataset ({data_size} chars).")

        prompt = create_modification_prompt(all_tables_data, ddl_schema=ddl_schema, user_feedback=user_feedback)

        response = client.models.generate_content(
            model=config.model['name'],
            contents=prompt,
            config=GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                top_p=config.generation['top_p'],
                top_k=config.generation['top_k'],
                response_mime_type="application/json",
                system_instruction=SYSTEM_PROMPT,
                safety_settings=SAFETY_SETTINGS
            )
        )
        if response.candidates[0].finish_reason == FinishReason.SAFETY:
            logger.warning("Response blocked by safety settings")
            return None
        
        modified_tables = json.loads(response.text)
        return modified_tables
    
    except json.JSONDecodeError as e:
        logger.error(f"Error parsing JSON response: {e}")
        return None
    except Exception as e:
        logger.error(f"Error modifying data: {e}")
        return None
