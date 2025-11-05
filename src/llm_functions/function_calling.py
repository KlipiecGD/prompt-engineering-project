from typing import Any, Optional
from google.genai.types import Tool, FunctionDeclaration
from google import genai
from google.genai.types import GenerateContentConfig, FinishReason, Content, Part, FunctionResponse, FunctionCall
import json

from src.config.config import config
from src.config.safety_settings import SAFETY_SETTINGS
from src.prompts.generation_prompts import create_generation_prompt, create_modification_prompt, SYSTEM_PROMPT
from src.database.db_validator import PostgreSQLValidator
from src.logging.logger import logger
from src.tracing.langfuse_client import trace_llm

# Function implementations for validation

def validate_synthetic_data(data: dict[str, list[dict[str, Any]]], validator: PostgreSQLValidator) -> dict[str, Any]:
    """
    Validates generated synthetic data by attempting to insert it into PostgreSQL database.
    Args:
        data (dict): Dictionary with table names as keys and list of records as values.
        validator (PostgreSQLValidator): Database validator instance.
    Returns:
        dict with validation result, error message, and error details.
    """
    if not validator:
        return {
            "valid": False,
            "error_message": "Database validator not available",
            "error_details": {"error_type": "ValidatorError", "error": "Validator not initialized"}
        }
    
    # Perform validation
    is_valid, error_message, error_details = validator.insert_data_with_validation(data)

    if is_valid:
        return {
            "valid": True,
            "error_message": None,
            "error_details": None
        }
    else:
        return {
            "valid": False,
            "error_message": error_message,
            "error_details": error_details
        }


def validate_modified_data(modified_tables: dict[str, list[dict[str, Any]]], validator: PostgreSQLValidator, current_data: dict[str, Any]) -> dict[str, Any]:
    """
    Validates modified data with enhanced error reporting.
    Args:
        modified_tables (dict): Dictionary with modified table names as keys and their complete new data as values.
        validator (PostgreSQLValidator): Database validator instance.
        current_data (dict): Current state of the database before modification.
    Returns:
        dict with validation result, error message, error details, and current database state.
    """
    if not validator:
        return {
            "valid": False,
            "error_message": "Database validator not available",
            "error_details": {"error_type": "ValidatorError", "error": "Validator not initialized"},
            "current_database_state": {}
        }
    
    # Perform validation
    is_valid, error_message, error_details = validator.validate_modified_tables(
        modified_tables=modified_tables,
    )
    
    if is_valid:
        return {
            "valid": True,
            "error_message": None,
            "error_details": None,
            "current_database_state": current_data
        }
    else:
        return {
            "valid": False,
            "error_message": error_message,
            "error_details": error_details,
            "current_database_state": current_data
        }


# Function Declarations for LLM Function Calling

validation_function_declaration = FunctionDeclaration(
    name="validate_synthetic_data",
    description="Validates generated synthetic data by attempting to insert it into PostgreSQL database. Checks all constraints and verifies referential integrity.",
    parameters={
        "type": "object",
        "properties": {
            "data": {
                "type": "object",
                "description": "Dictionary with table names as keys and list of records as values. Example: {'users': [{'id': 1, 'name': 'John'}], 'orders': [{'id': 1, 'user_id': 1}]}",
                "additionalProperties": {
                    "type": "array",
                    "items": {
                        "type": "object"
                    }
                }
            }
        },
        "required": ["data"]
    }
)

modification_validation_function_declaration = FunctionDeclaration(
    name="validate_modified_data",
    description="Validates modified data by updating it in the PostgreSQL database. Must include ALL rows for each modified table, not just changed rows. Checks all constraints including foreign keys to unchanged tables using deferred constraints.",
    parameters={
        "type": "object",
        "properties": {
            "modified_tables": {
                "type": "object",
                "description": "Dictionary with ONLY the modified table names as keys and their complete new data as values. Must include ALL rows for each modified table.",
                "additionalProperties": {
                    "type": "array",
                    "items": {
                        "type": "object"
                    }
                }
            }
        },
        "required": ["modified_tables"]
    }
)

# Wrap in tools
validation_tool = Tool(function_declarations=[validation_function_declaration])
modification_validation_tool = Tool(function_declarations=[modification_validation_function_declaration])


# Helper function to create error feedback
def create_validation_error_feedback(function_response: dict, generated_data: dict) -> str:
    """
    Create detailed error feedback for validation failures.
    Args:
        function_response (dict): The response from the validation function containing error details.
        generated_data (dict): The previously generated data that caused the error.
    Returns:
        str: Formatted feedback string.
    """
    error_details = function_response.get("error_details", {})
    error_message = function_response.get("error_message", "Unknown error")
    
    feedback = f"""
The previous data generation failed validation with the following error:

Error: {error_message}

Details:
- Table: {error_details.get('table', 'Unknown')}
- Row Index: {error_details.get('row_index', 'Unknown')}
- Error Type: {error_details.get('error_type', 'Unknown')}
- PostgreSQL Error: {error_details.get('error', 'Unknown')}

Problematic Row Data:
{json.dumps(error_details.get('row_data', {}), indent=2)}

Previous generated data that caused the error:
{json.dumps(generated_data, indent=2)}

"""

    return feedback


def create_modification_error_feedback(function_response: dict, modified_tables: dict, current_data: dict) -> str:
    """
    Create detailed error feedback for modification validation failures.
    Args:
        function_response (dict): The response from the validation function containing error details.
        modified_tables (dict): The modified tables that caused the error.
        current_data (dict): The current state of the database before modification.
    Returns:
        str: Formatted feedback string.
    """
    error_details = function_response.get("error_details", {})
    error_message = function_response.get("error_message", "Unknown error")
    
    feedback = f"""
Your previous modification failed validation with the following error:

Error: {error_message}

Error Details:
- Table: {error_details.get('table', 'Unknown')}
- Row Index: {error_details.get('row_index', 'Unknown')}
- Error Type: {error_details.get('error_type', 'Unknown')}
- PostgreSQL Error: {error_details.get('error', 'Unknown')}
Problematic Row:
{json.dumps(error_details.get('row_data', {}), indent=2)}

Current database state (before your modification):
{json.dumps(current_data, indent=2)}

Your modified tables that caused the error:
{json.dumps(modified_tables, indent=2)}
"""
    return feedback


# Data generation and modification with function calling

@trace_llm("synthetic_data_generation_with_function_calling")
def generate_synthetic_data_with_function_calling(
    client: genai.Client,
    validator: PostgreSQLValidator,
    ddl_schema: str,
    user_instructions: str,
    num_rows: int,
    temperature: float,
    max_tokens: int,
) -> tuple[Optional[dict[str, list[dict]]], bool, Optional[str], Optional[dict]]:
    """
    Generate synthetic data using function calling approach.
    The LLM can call validation function and iteratively fix errors.
    Args:
        client (genai.Client): GenAI client instance.
        validator (PostgreSQLValidator): Database validator instance.
        ddl_schema (str): The DDL schema string.
        user_instructions (str): Additional user instructions for data generation.
        num_rows (int): Number of rows to generate per table.
        temperature (float): LLM temperature setting.
        max_tokens (int): Maximum tokens for LLM response.
    Returns:
        tuple: (generated_data, success_flag, error_message, error_details)
    """
    
    # Ensure connection and schema
    if not validator.connect():
        return None, False, "Failed to connect to PostgreSQL database.", None
    
    schema_success, schema_error = validator.create_schema_from_ddl(ddl_schema)
    if not schema_success:
        return None, False, f"Failed to create DDL schema: {schema_error}", None
    
    # Initial prompt - improved to prevent malformed function calls
    prompt = create_generation_prompt(ddl_schema, user_instructions, num_rows)
    prompt += """

CRITICAL INSTRUCTION: After generating the data, you must validate it by calling the validate_synthetic_data function.

To call the function, use this exact format:
- Function name: validate_synthetic_data
- Parameter: data (a dictionary with table names as keys and arrays of records as values)

DO NOT wrap the function call in print() or any other code.
DO NOT use default_api or any prefix.
Simply call: validate_synthetic_data with the data parameter.

If validation fails, analyze the error and regenerate the data with corrections.
Continue until validation passes.
"""
    
    messages = [Content(role="user", parts=[Part(text=prompt)])]
    
    iterations = 0
    max_iterations = 10
    
    logger.info("🔄 Starting function calling generation...")
    
    while iterations < max_iterations:
        iterations += 1
        logger.info(f"\n--- Iteration {iterations}/{max_iterations} ---")
        
        try:
            response = client.models.generate_content(
                model=config.model['name'],
                contents=messages,
                config=GenerateContentConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                    tools=[validation_tool],
                    system_instruction=SYSTEM_PROMPT,
                    safety_settings=SAFETY_SETTINGS
                )
            )
            
            # Handle malformed function calls
            if response.candidates[0].finish_reason == FinishReason.MALFORMED_FUNCTION_CALL:
                logger.warning("⚠️ Malformed function call detected")
                finish_message = response.candidates[0].finish_message
                logger.debug(f"Finish message: {finish_message}")
                
                # Add error feedback to conversation
                error_msg = """
Your previous function call was malformed. 

IMPORTANT: Do NOT use print(), default_api, or any wrapper around the function call.

Call the function directly like this:
validate_synthetic_data(data=your_data_dictionary)

Please try again with the correct format.
"""
                messages.append(Content(role="user", parts=[Part(text=error_msg)]))
                continue
            
            if response.candidates[0].finish_reason == FinishReason.SAFETY:
                logger.warning("Response blocked by safety settings")
                return None, False, "Response blocked by safety settings", None
            
            # Check response structure
            if not response.candidates or not response.candidates[0].content.parts:
                logger.warning(f"⚠️ Empty or malformed response from LLM")
                return None, False, "Empty response from LLM", None
            
            # Check if LLM wants to call a function
            part = response.candidates[0].content.parts[0]
            if hasattr(part, 'function_call') and part.function_call:
                function_call = part.function_call

                logger.info(f"📞 LLM calling: {function_call.name}")

                if function_call.name == "validate_synthetic_data":
                    data_to_validate = dict(function_call.args["data"])
                    logger.info(f"📊 Validating tables: {list(data_to_validate.keys())}")
                    
                    # Call the actual validation function
                    function_response = validate_synthetic_data(data_to_validate, validator)
                    
                    if function_response["valid"]:
                        logger.info("✅ Validation successful!")
                        validator.disconnect()
                        return data_to_validate, True, None, None
                    else:
                        logger.error(f"❌ Validation failed: {function_response['error_message']}")

                        # Create error feedback
                        error_feedback = create_validation_error_feedback(function_response, data_to_validate)

                        # Add function call and response to conversation
                        messages.append(
                            Content(
                                role="model", 
                                parts=[Part(function_call=function_call)]
                            )
                        )
                        messages.append(
                            Content(
                                role="user",
                                parts=[Part(function_response=FunctionResponse(
                                    name=function_call.name, 
                                    response=function_response
                                ))]
                            )
                        )
                        
                        # Add error feedback as additional user message
                        messages.append(
                            Content(
                                role="user", 
                                parts=[Part(text=error_feedback)]
                            )
                        )

                        # Recreate schema to reset state
                        validator.create_schema_from_ddl(ddl_schema)
                        
                        continue
            
            else:
                # LLM provided text response without function call
                if hasattr(part, 'text') and part.text:
                    response_text = part.text
                    logger.info(f"💬 LLM response (no function call): {response_text[:200]}...")
                    if "I can only help with generating synthetic data based on the provided DDL schema." in response_text:
                        logger.info("ℹ️ LLM indicated inability to assist further.")
                        validator.disconnect()
                        return None, False, "User message is invalid.", None
                    
                    # Prompt LLM to call the function
                    reminder = """
You must call the validate_synthetic_data function to validate the data.
Do not just describe the data - actually call the function with the data parameter.
"""
                    messages.append(Content(role="model", parts=[part]))
                    messages.append(Content(role="user", parts=[Part(text=reminder)]))
                    continue
                else:
                    logger.error(f"⚠️ Unexpected response part structure: {part}")
                    validator.disconnect()
                    return None, False, "Unexpected response structure from LLM", None
        
        except Exception as e:
            logger.error(f"❌ Error in iteration {iterations}: {e}")
            validator.disconnect()
            return None, False, f"Function calling error: {str(e)}", {
                'error_type': 'FunctionCallingError',
                'error': str(e)
            }
    
    logger.error(f"⚠️ Max iterations ({max_iterations}) reached")
    validator.disconnect()
    return None, False, f"Max iterations reached without valid data", None


@trace_llm("data_modification_with_function_calling")
def modify_data_with_function_calling(
    client: genai.Client,
    validator: PostgreSQLValidator,
    ddl_schema: str,
    user_feedback: str,
    temperature: float,
    max_tokens: int,
) -> tuple[Optional[dict[str, list[dict]]], bool, Optional[str], Optional[dict]]:
    """
    Modify data using function calling approach.
    The LLM can call validation function and iteratively fix errors.

    Args:
        client (genai.Client): GenAI client instance.
        validator (PostgreSQLValidator): Database validator instance.
        ddl_schema (str): The DDL schema string.
        user_feedback (str): User's modification instructions.
        temperature (float): LLM temperature setting.
        max_tokens (int): Maximum tokens for LLM response.
    Returns:
        tuple: (modified_data, success_flag, error_message, error_details)
    """
    
    # Fetch current data from database
    current_data = validator.fetch_all_data()
    if not current_data:
        return None, False, "Failed to fetch current data from database", {
            'error_type': 'DatabaseFetchError',
            'error': 'Could not retrieve current data'
        }

    logger.info(f"Fetched current data from DB: {list(current_data.keys())}")

    # Initial prompt - improved to prevent malformed function calls
    prompt = create_modification_prompt(current_data, ddl_schema, user_feedback)
    prompt += """

CRITICAL INSTRUCTION: After modifying the data, you must validate it by calling the validate_modified_data function.

To call the function, use this exact format:
- Function name: validate_modified_data
- Parameter: modified_tables (a dictionary with ONLY the modified table names and their complete data)

DO NOT wrap the function call in print() or any other code.
DO NOT use default_api or any prefix.
Simply call: validate_modified_data with the modified_tables parameter.

Pass ONLY the tables you modified (with ALL their rows) to the function.
If validation fails, analyze the error and regenerate with corrections.
Continue until validation passes.
"""

    messages = [Content(role="user", parts=[Part(text=prompt)])]

    iterations = 0
    max_iterations = 10

    logger.info("🔄 Starting function calling modification...")

    while iterations < max_iterations:
        iterations += 1
        logger.info(f"\n--- Modification Iteration {iterations}/{max_iterations} ---")
        
        try:
            response = client.models.generate_content(
                model=config.model['name'],
                contents=messages,
                config=GenerateContentConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                    tools=[modification_validation_tool],
                    system_instruction=SYSTEM_PROMPT,
                    safety_settings=SAFETY_SETTINGS
                )
            )
            
            # Handle malformed function calls
            if response.candidates[0].finish_reason == FinishReason.MALFORMED_FUNCTION_CALL:
                logger.warning("⚠️ Malformed function call detected")
                finish_message = response.candidates[0].finish_message
                logger.debug(f"Finish message: {finish_message}")
                
                # Add error feedback to conversation
                error_msg = """
Your previous function call was malformed.

IMPORTANT: Do NOT use print(), default_api, or any wrapper around the function call.

Call the function directly like this:
validate_modified_data(modified_tables=your_modified_tables_dictionary)

The modified_tables parameter should contain ONLY the tables you modified, with ALL their rows.

Please try again with the correct format.
"""
                messages.append(Content(role="user", parts=[Part(text=error_msg)]))
                continue
            
            if response.candidates[0].finish_reason == FinishReason.SAFETY:
                logger.warning("Response blocked by safety settings")
                return None, False, "Response blocked by safety settings", None
            
            # Check response structure
            if not response.candidates or not response.candidates[0].content.parts:
                logger.info(f"⚠️ Empty or malformed response from LLM")
                logger.debug(f"Response content: {response}")
                return None, False, "Empty response from LLM", None
            
            # Check if LLM wants to call a function
            part = response.candidates[0].content.parts[0]
            if hasattr(part, 'function_call') and part.function_call:
                function_call = part.function_call

                logger.info(f"📞 LLM calling: {function_call.name}")

                if function_call.name == "validate_modified_data":
                    modified_tables = dict(function_call.args["modified_tables"])
                    logger.info(f"📊 Validating modifications to: {list(modified_tables.keys())}")

                    # Call the actual validation function
                    function_response = validate_modified_data(modified_tables, validator, current_data)
                    
                    if function_response["valid"]:
                        logger.info("✅ Modification validation successful!")
                        final_data = current_data.copy()
                        final_data.update(modified_tables)
                        return final_data, True, None, None
                    else:
                        logger.error(f"❌ Validation failed: {function_response['error_message']}")
                        
                        # Create error feedback
                        error_feedback = create_modification_error_feedback(function_response, modified_tables, current_data)
                        
                        # Add function call and response to conversation
                        messages.append(Content(
                            role="model", 
                            parts=[Part(function_call=function_call)]
                        ))
                        messages.append(Content(
                            role="user",
                            parts=[Part(function_response=FunctionResponse(
                                name=function_call.name, 
                                response=function_response
                            ))]
                        ))
                        
                        # Add error feedback as additional user message
                        messages.append(Content(
                            role="user",
                            parts=[Part(text=error_feedback)]
                        ))

                        continue
            
            else:
                # LLM provided text response without function call
                if hasattr(part, 'text') and part.text:
                    response_text = part.text
                    logger.info(f"💬 LLM response (no function call): {response_text[:200]}...")
                    if "I can only help with generating synthetic data based on the provided DDL schema." in response_text:
                        logger.info("ℹ️ LLM indicated inability to assist further.")
                        return None, False, "User message is invalid.", None
                    
                    # Prompt LLM to call the function
                    reminder = """
You must call the validate_modified_data function to validate the modifications.
Do not just describe the modifications - actually call the function with the modified_tables parameter.
"""
                    messages.append(Content(role="model", parts=[part]))
                    messages.append(Content(role="user", parts=[Part(text=reminder)]))
                    continue
                    
                else:
                    logger.error(f"⚠️ Unexpected response part structure: {part}")
                    return None, False, "Unexpected response structure from LLM", None
        
        except Exception as e:
            logger.error(f"❌ Error in iteration {iterations}: {e}")
            return None, False, f"Function calling error: {str(e)}", {
                'error_type': 'FunctionCallingError',
                'error': str(e)
            }
    
    logger.error(f"⚠️ Max iterations ({max_iterations}) reached")
    return None, False, f"Max iterations reached without valid modifications", None