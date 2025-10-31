import json
from google import genai
from google.genai.types import GenerateContentConfig
from typing import Optional

from config.config import config
from prompts import SYSTEM_PROMPT, create_generation_prompt, create_modification_prompt


def get_client() -> genai.Client:
    """Initialize and return the Vertex AI client."""
    return genai.Client(
        vertexai=True,
        project=config.gcp['project_id'],
        location=config.gcp['location']
    )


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
                system_instruction=SYSTEM_PROMPT
            )
        )
        
        generated_data = json.loads(response.text)
        return generated_data
    
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON response: {e}")
        return None
    except Exception as e:
        print(f"Error generating data: {e}")
        return None


def modify_data_based_on_feedback(
    client: genai.Client,
    all_tables_data: dict[str, list[dict]],
    user_feedback: str,
    temperature: float,
    max_tokens: int
) -> Optional[dict[str, list[dict]]]:
    """
    Modify data based on user feedback. LLM determines which table(s) to modify.
    
    Args:
        client (genai.Client): Gemini client instance
        all_tables_data (dict[str, list[dict]]): dictionary with all table names and their COMPLETE data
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
        
        prompt = create_modification_prompt(all_tables_data, user_feedback)
        
        response = client.models.generate_content(
            model=config.model['name'],
            contents=prompt,
            config=GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                top_p=config.generation['top_p'],
                top_k=config.generation['top_k'],
                response_mime_type="application/json",
                system_instruction=SYSTEM_PROMPT
            )
        )
        
        modified_tables = json.loads(response.text)
        return modified_tables
    
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON response: {e}")
        return None
    except Exception as e:
        print(f"Error modifying data: {e}")
        return None


def generate_with_streaming(
    client: genai.Client,
    ddl_schema: str,
    user_instructions: str,
    num_rows: int,
    temperature: float,
    max_tokens: int
):
    """
    Generate synthetic data with streaming for real-time feedback.
    
    Args:
        client (genai.Client): Gemini client instance
        ddl_schema (str): DDL schema string
        user_instructions (str): Additional instructions from user
        num_rows (int): Number of rows to generate per table
        temperature (float): Generation temperature
        max_tokens (int): Maximum output tokens

    Yields:
        Text chunks as they are generated
    """
    try:
        prompt = create_generation_prompt(ddl_schema, user_instructions, num_rows)
        
        response = client.models.generate_content_stream(
            model=config.model['name'],
            contents=prompt,
            config=GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                top_p=config.generation['top_p'],
                top_k=config.generation['top_k'],
                response_mime_type="application/json",
                system_instruction=SYSTEM_PROMPT
            )
        )
        
        full_response = ""
        for chunk in response:
            if chunk.text:
                full_response += chunk.text
                yield chunk.text
        
        # Return the complete parsed data
        return json.loads(full_response)
    
    except Exception as e:
        print(f"Error in streaming generation: {e}")
        return None