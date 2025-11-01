import json
import os
from google import genai
from google.genai.types import GenerateContentConfig
from typing import Optional
from dotenv import load_dotenv

from src.config.config import config
from src.prompts.prompts import SYSTEM_PROMPT, create_generation_prompt, create_modification_prompt
from src.database.db_validator import PostgreSQLValidator

load_dotenv()
project_id = os.getenv("GCP_PROJECT_ID")
location = os.getenv("GCP_LOCATION")


def get_client() -> genai.Client:
    """Initialize and return the Vertex AI client."""
    return genai.Client(
        vertexai=True,
        project=project_id,
        location=location
    )

# DEPRECATED FUNCTION - use generate_synthetic_data_with_validation instead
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

# DEPRECATED FUNCTION - use modify_data_with_validation instead
def modify_data_based_on_feedback(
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
    
def generate_synthetic_data_with_validation(
    client: genai.Client,
    validator: PostgreSQLValidator,
    ddl_schema: str,
    user_instructions: str,
    num_rows: int,
    temperature: float,
    max_tokens: int,
    max_retries: int = 3,
) -> tuple[Optional[dict[str, list[dict]]], bool, Optional[str], Optional[dict]]:
    """
    Generates synthetic data and validates it against PostgreSQL DDL, using
    validation errors as feedback to the LLM in a retry loop.
    
    Args:
        client (genai.Client): Gemini client instance.
        validator (PostgreSQLValidator): Initialized PostgreSQL validator instance.
        ddl_schema (str): DDL schema string used for generation and validation.
        user_instructions (str): Additional instructions from user.
        num_rows (int): Number of rows to generate per table.
        temperature (float): Generation temperature.
        max_tokens (int): Maximum output tokens.
        max_retries (int): Maximum number of attempts to regenerate and validate.
    
    Returns:
        tuple[
            generated_data: Optional[dict], 
            is_valid: bool, 
            error_message: Optional[str], 
            error_details: Optional[dict]
        ]:
        - generated_data: The final generated data (dict), or None if generation failed.
        - is_valid: True if data was successfully inserted/validated, False otherwise.
        - error_message: High-level error message (None if success).
        - error_details: Detailed validation error information (None if success/gen error).
    """

    # Establish connection and create schema once before the loop
    if not validator.connect():
        return None, False, "Failed to connect to PostgreSQL database.", None
    
    # Create schema from DDL
    schema_success, schema_error = validator.create_schema_from_ddl(ddl_schema)
    if not schema_success:
        validator.disconnect()
        return None, False, f"Failed to create DDL schema for validation: {schema_error}", None

    # Initial prompt content
    initial_prompt = create_generation_prompt(ddl_schema, user_instructions, num_rows)
    
    generated_data = None
    last_error_message = None
    last_error_details = None
    current_prompt = initial_prompt
    
    # Retry loop
    for attempt in range(max_retries):
        print(f"Attempt {attempt + 1}/{max_retries}...")
        
        # Generate and validate data
        try:
            # Generate data
            response = client.models.generate_content(
                model=config.model['name'],
                contents=current_prompt,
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
            
            # Validate the generated data
            is_valid, error_message, error_details = validator.insert_data_with_validation(generated_data)
            
            if is_valid:
                # Success! Clean up and return
                validator.disconnect()
                return generated_data, True, None, None
            
            # Validation failed - store error info
            last_error_message = error_message
            last_error_details = error_details
            
            print(f"Validation failed: {error_message}")
            print(f"Error details: {error_details}")
            
            # If this was the last retry, return with failure
            if attempt == max_retries - 1:
                validator.disconnect()
                return generated_data, False, last_error_message, last_error_details
            
            # Prepare feedback prompt for next iteration
            error_feedback = f"""
The previous data generation failed validation with the following error:

Error: {error_message}

Details:
- Table: {error_details.get('table', 'Unknown')}
- Row Index: {error_details.get('row_index', 'Unknown')}
- Error Type: {error_details.get('error_type', 'Unknown')}
- Error Details: {error_details.get('error', 'Unknown')}

Problematic Row Data:
{json.dumps(error_details.get('row_data', {}), indent=2)}

Please regenerate the data, fixing this specific error. Pay special attention to:
1. Data type correctness
2. Constraint violations (UNIQUE, NOT NULL, CHECK, FOREIGN KEY)
3. Referential integrity (ensure foreign keys reference existing primary keys)
4. Value ranges and formats

Generated data that caused the error:
{json.dumps(generated_data, indent=2)}
"""
            
            # Update prompt with error feedback for next iteration
            current_prompt = initial_prompt + "\n\n" + error_feedback
            
            # Recreate schema for next attempt (clean slate)
            validator.create_schema_from_ddl(ddl_schema)
            
        except json.JSONDecodeError as e:
            last_error_message = f"JSON parsing error: {str(e)}"
            last_error_details = {'error_type': 'JSONDecodeError', 'error': str(e)}
            print(last_error_message)
            
            # If this was the last retry, return with failure
            if attempt == max_retries - 1:
                validator.disconnect()
                return None, False, last_error_message, last_error_details
            
            # For JSON errors, add specific feedback
            current_prompt = initial_prompt + f"\n\nPrevious attempt failed to generate valid JSON. Error: {str(e)}\nPlease ensure the output is valid JSON format."
            continue
            
        except Exception as e:
            last_error_message = f"Generation error: {str(e)}"
            last_error_details = {'error_type': 'GenerationError', 'error': str(e)}
            print(last_error_message)
            
            # If this was the last retry, return with failure
            if attempt == max_retries - 1:
                validator.disconnect()
                return None, False, last_error_message, last_error_details
            
            # For generation errors, retry with same prompt
            continue
    
    # Should not reach here, but just in case
    validator.disconnect()
    return generated_data, False, last_error_message, last_error_details

def modify_data_with_validation(
    client: genai.Client,
    validator: PostgreSQLValidator,
    ddl_schema: str,
    user_feedback: str,
    temperature: float,
    max_tokens: int,
    max_retries: int = 3,
) -> tuple[Optional[dict[str, list[dict]]], bool, Optional[str], Optional[dict]]:
    """
    Modify data based on user feedback, validate it, and update the database.
    Fetches current data from DB, modifies only affected tables, validates changes.
    
    Args:
        client: Gemini client instance
        validator: PostgreSQL validator instance
        ddl_schema: DDL schema string
        user_feedback: User's modification instructions
        temperature: Generation temperature
        max_tokens: Maximum output tokens
        max_retries: Maximum number of retry attempts
    
    Returns:
        tuple[all_data_after_modification, is_valid, error_message, error_details]
    """
    
    # Fetch current data from database
    current_data = validator.fetch_all_data()
    if not current_data:
        return None, False, "Failed to fetch current data from database", {
            'error_type': 'DatabaseFetchError',
            'error': 'Could not retrieve current data'
        }
    
    print(f"Fetched current data from DB: {list(current_data.keys())}")
    
    initial_prompt = create_modification_prompt(current_data, ddl_schema, user_feedback)
    current_prompt = initial_prompt
    
    last_error_message = None
    last_error_details = None
    modified_tables = None
    
    for attempt in range(max_retries):
        print(f"Modification attempt {attempt + 1}/{max_retries}...")
        
        try:
            # Generate modified data (LLM returns only modified tables)
            response = client.models.generate_content(
                model=config.model['name'],
                contents=current_prompt,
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
            print(f"LLM modified tables: {list(modified_tables.keys())}")
            
            # Validate ONLY the modified tables against constraints
            is_valid, error_message, error_details = validator.validate_modified_tables(
                modified_tables=modified_tables,
            )
            
            if is_valid:
                print("✅ Modification validated successfully!")
                # Return complete data (current + modifications)
                final_data = current_data.copy()
                final_data.update(modified_tables)
                return final_data, True, None, None
            
            # Validation failed
            last_error_message = error_message
            last_error_details = error_details
            
            print(f"Validation failed: {error_message}")
            
            if attempt == max_retries - 1:
                return None, False, last_error_message, last_error_details
            
            # Prepare feedback for next attempt
            error_feedback = f"""
Your previous modification failed validation with the following error:

Error: {error_message}

Error Details:
- Table: {error_details.get('table', 'Unknown')}
- Row Index: {error_details.get('row_index', 'Unknown')}
- Error Type: {error_details.get('error_type', 'Unknown')}
- Database Error: {error_details.get('error', 'Unknown')}

Problematic Row:
{json.dumps(error_details.get('row_data', {}), indent=2)}

CRITICAL: You must fix this error while maintaining referential integrity with other tables.
Remember to regenerate COMPLETE table data (all rows), not just the modified rows.

Current database state:
{json.dumps(current_data, indent=2)}

Your modified tables that caused the error:
{json.dumps(modified_tables, indent=2)}
"""
            
            current_prompt = initial_prompt + "\n\n" + error_feedback
            
        except json.JSONDecodeError as e:
            last_error_message = f"JSON parsing error: {str(e)}"
            last_error_details = {'error_type': 'JSONDecodeError', 'error': str(e)}
            print(last_error_message)
            
            if attempt == max_retries - 1:
                return None, False, last_error_message, last_error_details
            
            current_prompt = initial_prompt + f"\n\nPrevious attempt failed to generate valid JSON. Error: {str(e)}\nPlease ensure the output is valid JSON format."
            continue
            
        except Exception as e:
            last_error_message = f"Modification error: {str(e)}"
            last_error_details = {'error_type': 'ModificationError', 'error': str(e)}
            print(last_error_message)
            
            if attempt == max_retries - 1:
                return None, False, last_error_message, last_error_details
            continue
    
    return None, False, last_error_message, last_error_details