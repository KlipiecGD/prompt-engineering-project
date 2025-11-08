import json
from google import genai
from google.genai.types import GenerateContentConfig, FinishReason
from typing import Optional

from src.config.config import config
from src.config.safety_settings import SAFETY_SETTINGS
from src.tracing.langfuse_client import trace_llm
from src.prompts.prompt_loader import prompt_loader
from src.database.db_validator import PostgreSQLValidator
from src.logging.logger import logger


@trace_llm(name="generate_synthetic_data_with_validation", check_jailbreak=True)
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
    initial_prompt = prompt_loader.get_data_generation_prompt(ddl_schema, user_instructions, num_rows)

    generated_data = None
    last_error_message = None
    last_error_details = None
    current_prompt = initial_prompt
    
    # Retry loop
    for attempt in range(max_retries):
        logger.info(f"Attempt {attempt + 1}/{max_retries}...")
        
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
                    system_instruction=prompt_loader.get_data_generation_system_prompt(),
                    safety_settings=SAFETY_SETTINGS
                )
            )

            if response.candidates[0].finish_reason == FinishReason.SAFETY:
                logger.warning("Response blocked by safety settings")
                return None, False, "Response blocked by safety settings", None
            
            generated_data = json.loads(response.text)
            
            # Validate the generated data
            is_valid, error_message, error_details = validator.insert_data_with_validation(generated_data)
            
            if is_valid:
                # Success! Clean up and return
                logger.info("Data generated and validated successfully!")
                validator.disconnect()
                return generated_data, True, None, None
            
            # Validation failed - store error info
            last_error_message = error_message
            last_error_details = error_details

            logger.error(f"Validation failed: {error_message}")
            logger.error(f"Error details: {error_details}")

            # If this was the last retry, return with failure
            if attempt == max_retries - 1:
                validator.disconnect()
                return generated_data, False, last_error_message, last_error_details
            
            # Prepare feedback prompt for next iteration using prompt loader
            error_feedback = prompt_loader.get_validation_generation_error_feedback(
                error_message=error_message,
                error_details=error_details,
                generated_data=generated_data
            )
            
            # Update prompt with error feedback for next iteration
            current_prompt = initial_prompt + "\n\n" + error_feedback
            
            # Recreate schema for next attempt
            validator.create_schema_from_ddl(ddl_schema)
            
        except json.JSONDecodeError as e:
            last_error_message = f"JSON parsing error: {str(e)}"
            last_error_details = {'error_type': 'JSONDecodeError', 'error': str(e)}
            logger.error(last_error_message)
            
            # If this was the last retry, return with failure
            if attempt == max_retries - 1:
                validator.disconnect()
                return None, False, last_error_message, last_error_details
            
            # For JSON errors, add specific feedback using prompt loader
            json_error_feedback = prompt_loader.get_validation_json_decode_error_feedback(str(e))
            current_prompt = initial_prompt + "\n\n" + json_error_feedback
            continue
            
        except Exception as e:
            last_error_message = f"Generation error: {str(e)}"
            last_error_details = {'error_type': 'GenerationError', 'error': str(e)}
            logger.error(last_error_message)
            
            # If this was the last retry, return with failure
            if attempt == max_retries - 1:
                validator.disconnect()
                return None, False, last_error_message, last_error_details
            
            # For generation errors, retry with same prompt
            continue
    
    # Should not reach here, but just in case
    validator.disconnect()
    return generated_data, False, last_error_message, last_error_details


@trace_llm(name="modify_data_with_validation", check_jailbreak=True)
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
        client (genai.Client): Gemini client instance
        validator (PostgreSQLValidator): PostgreSQL validator instance
        ddl_schema (str): DDL schema string
        user_feedback (str): User's modification instructions
        temperature (float): Generation temperature
        max_tokens (int): Maximum output tokens
        max_retries (int): Maximum number of retry attempts

    Returns:
        tuple[all_data_after_modification, is_valid, error_message, error_details]: The result of the modification process
    """
    
    # Fetch current data from database
    current_data = validator.fetch_all_data()
    if not current_data:
        return None, False, "Failed to fetch current data from database", {
            'error_type': 'DatabaseFetchError',
            'error': 'Could not retrieve current data'
        }

    logger.info(f"Fetched current data from DB: {list(current_data.keys())}")

    initial_prompt = prompt_loader.get_data_modification_prompt(all_tables_data=current_data, ddl_schema=ddl_schema, user_feedback=user_feedback)
    current_prompt = initial_prompt
    
    last_error_message = None
    last_error_details = None
    modified_tables = None
    
    for attempt in range(max_retries):
        logger.info(f"Modification attempt {attempt + 1}/{max_retries}...")
        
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
                    system_instruction=prompt_loader.get_data_generation_system_prompt(),
                    safety_settings=SAFETY_SETTINGS
                )
            )

            if response.candidates[0].finish_reason == FinishReason.SAFETY:
                logger.warning("Response blocked by safety settings")
                return None, False, "Response blocked by safety settings", None

            modified_tables = json.loads(response.text)
            logger.info(f"LLM modified tables: {list(modified_tables.keys())}")
            
            # Validate ONLY the modified tables against constraints
            is_valid, error_message, error_details = validator.validate_modified_tables(
                modified_tables=modified_tables,
            )
            
            if is_valid:
                logger.info("Modification validated successfully!")
                # Return complete data (current + modifications)
                final_data = current_data.copy()
                final_data.update(modified_tables)
                return final_data, True, None, None
            
            # Validation failed
            last_error_message = error_message
            last_error_details = error_details
            
            logger.info(f"Validation failed: {error_message}")
            
            if attempt == max_retries - 1:
                return None, False, last_error_message, last_error_details
            
            # Prepare feedback for next attempt using prompt loader
            error_feedback = prompt_loader.get_validation_modification_error_feedback(
                error_message=error_message,
                error_details=error_details,
                modified_tables=modified_tables,
                current_data=current_data
            )
            
            current_prompt = initial_prompt + "\n\n" + error_feedback
            
        except json.JSONDecodeError as e:
            last_error_message = f"JSON parsing error: {str(e)}"
            last_error_details = {'error_type': 'JSONDecodeError', 'error': str(e)}
            logger.error(last_error_message)
            
            if attempt == max_retries - 1:
                return None, False, last_error_message, last_error_details
            
            # For JSON errors, add specific feedback using prompt loader
            json_error_feedback = prompt_loader.get_validation_json_decode_error_feedback(str(e))
            current_prompt = initial_prompt + "\n\n" + json_error_feedback
            continue
            
        except Exception as e:
            last_error_message = f"Modification error: {str(e)}"
            last_error_details = {'error_type': 'ModificationError', 'error': str(e)}
            logger.error(last_error_message)
            
            if attempt == max_retries - 1:
                return None, False, last_error_message, last_error_details
            continue
    
    return None, False, last_error_message, last_error_details