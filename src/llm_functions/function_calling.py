from typing import Any, Optional
from google.genai.types import Tool, FunctionDeclaration
from google import genai
from google.genai.types import GenerateContentConfig, FinishReason
import json
import traceback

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
    """Create detailed error feedback for validation failures."""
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
"""
    
    # Add detail if available (contains FK constraint info)
    if error_details.get('detail'):
        feedback += f"- Detail: {error_details.get('detail')}\n"
    
    # Add insertion order if available
    if error_details.get('insertion_order'):
        feedback += f"- Insertion Order: {error_details.get('insertion_order')}\n"
    
    feedback += f"""
Problematic Row Data:
{json.dumps(error_details.get('row_data', {}), indent=2)}

CRITICAL INSTRUCTIONS FOR FIXING THIS ERROR:
1. Foreign key values MUST exist in the parent table's primary key column
2. Ensure parent table data is generated BEFORE child table data
3. Verify that the foreign key value you're using actually exists in the referenced table
4. Check the insertion order above - tables are inserted in dependency order

Please regenerate ALL the data with these fixes. Pay special attention to:
- Data type correctness
- Constraint violations (UNIQUE, NOT NULL, CHECK, FOREIGN KEY)
- Referential integrity (ensure foreign keys reference existing primary keys)
- Value ranges and formats

Previous generated data that caused the error:
{json.dumps(generated_data, indent=2)}
"""
    return feedback


def create_modification_error_feedback(function_response: dict, modified_tables: dict, current_data: dict) -> str:
    """Create detailed error feedback for modification validation failures."""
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
"""
    
    # Add detail if available
    if error_details.get('detail'):
        feedback += f"- Detail: {error_details.get('detail')}\n"
    
    feedback += f"""
Problematic Row:
{json.dumps(error_details.get('row_data', {}), indent=2)}

CRITICAL: You must fix this error while maintaining referential integrity with other tables.
Remember to regenerate COMPLETE table data (all rows), not just the modified rows.

Key points:
1. If you're modifying a table with foreign keys, ensure referenced values exist
2. If you're modifying a parent table, you may need to also modify child tables
3. Check that all foreign key relationships remain valid after the modification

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
    """
    
    # Ensure connection and schema
    if not validator.connect():
        return None, False, "Failed to connect to PostgreSQL database.", None
    
    schema_success, schema_error = validator.create_schema_from_ddl(ddl_schema)
    if not schema_success:
        return None, False, f"Failed to create DDL schema: {schema_error}", None
    
    # Initial prompt
    prompt = create_generation_prompt(ddl_schema, user_instructions, num_rows)
    prompt += """

IMPORTANT: After generating the data, YOU MUST CALL the validate_synthetic_data function to check if it's valid.
If validation fails, analyze the error details, then regenerate the data with corrections.
Continue this process until the data passes validation. Pay attention to referential integrity and constraints.
"""
    
    messages = [{"role": "user", "parts": [{"text": prompt}]}]
    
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
            
            if response.candidates[0].finish_reason == FinishReason.SAFETY:
                logger.warning("Response blocked by safety settings")
                return None, False, "Response blocked by safety settings", None
            
            # Check response structure
            if not response.candidates or not response.candidates[0].content.parts:
                logger.info(f"⚠️ Empty or malformed response from LLM")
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
                        logger.info(f"❌ Validation failed: {function_response['error_message']}")
                        logger.info(data_to_validate)

                        # Create error feedback
                        error_feedback = create_validation_error_feedback(function_response, data_to_validate)

                        # Add function call and response to conversation
                        messages.append({
                            "role": "model",
                            "parts": [{"function_call": function_call}]
                        })
                        messages.append({
                            "role": "user",
                            "parts": [{"function_response": {
                                "name": function_call.name,
                                "response": function_response
                            }}]
                        })
                        
                        # Add error feedback as additional user message
                        messages.append({
                            "role": "user",
                            "parts": [{"text": error_feedback}]
                        })
                        
                        # Recrete schema to reset state
                        validator.create_schema_from_ddl(ddl_schema)
                        
                        continue
            
            else:
                # LLM provided text response without function call
                if hasattr(part, 'text') and part.text:
                    response_text = part.text
                    logger.info(f"💬 LLM response (no function call): {response_text[:200]}...")
                    
                    try:
                        final_data = json.loads(response_text)
                        function_response = validate_synthetic_data(final_data, validator)
                        
                        if function_response["valid"]:
                            validator.disconnect()
                            return final_data, True, None, None
                        else:
                            validator.disconnect()
                            return final_data, False, function_response["error_message"], function_response["error_details"]
                            
                    except json.JSONDecodeError:
                        validator.disconnect()
                        return None, False, "LLM did not call validation function or return valid JSON", None
                else:
                    logger.info(f"⚠️ Unexpected response part structure: {part}")
                    validator.disconnect()
                    return None, False, "Unexpected response structure from LLM", None
        
        except Exception as e:
            logger.info(f"❌ Error in iteration {iterations}: {e}")
            traceback.print_exc()
            validator.disconnect()
            return None, False, f"Function calling error: {str(e)}", {
                'error_type': 'FunctionCallingError',
                'error': str(e)
            }
    
    logger.info(f"⚠️ Max iterations ({max_iterations}) reached")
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
    """
    
    # Fetch current data from database
    current_data = validator.fetch_all_data()
    if not current_data:
        return None, False, "Failed to fetch current data from database", {
            'error_type': 'DatabaseFetchError',
            'error': 'Could not retrieve current data'
        }

    logger.info(f"Fetched current data from DB: {list(current_data.keys())}")

    # Initial prompt
    prompt = create_modification_prompt(current_data, ddl_schema, user_feedback)
    prompt += """

IMPORTANT: After modifying the data, you MUST CALL the validate_modified_data function to check if it's valid.
Pass ONLY the tables you modified (with ALL their rows) to the function.
If validation fails, analyze the error details, then regenerate with corrections.
Continue until the data passes validation.
"""
    
    messages = [{"role": "user", "parts": [{"text": prompt}]}]
    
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
            
            if response.candidates[0].finish_reason == FinishReason.SAFETY:
                logger.warning("Response blocked by safety settings")
                return None, False, "Response blocked by safety settings", None
            
            # Check response structure
            if not response.candidates or not response.candidates[0].content.parts:
                logger.info(f"⚠️ Empty or malformed response from LLM")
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
                        logger.info(f"❌ Validation failed: {function_response['error_message']}")
                        
                        # Create error feedback
                        error_feedback = create_modification_error_feedback(function_response, modified_tables, current_data)
                        
                        # Add function call and response to conversation
                        messages.append({
                            "role": "model",
                            "parts": [{"function_call": function_call}]
                        })
                        messages.append({
                            "role": "user",
                            "parts": [{"function_response": {
                                "name": function_call.name,
                                "response": function_response
                            }}]
                        })
                        
                        # Add error feedback as additional user message
                        messages.append({
                            "role": "user",
                            "parts": [{"text": error_feedback}]
                        })
                        
                        continue
            
            else:
                # LLM provided text response without function call
                response_text = response.candidates[0].content.parts[0].text
                logger.info(f"💬 LLM response (no function call): {response_text[:200]}...")
                
                try:
                    modified_tables = json.loads(response_text)
                    function_response = validate_modified_data(modified_tables, validator, current_data)

                    if function_response["valid"]:
                        final_data = current_data.copy()
                        final_data.update(modified_tables)
                        return final_data, True, None, None
                    else:
                        return None, False, function_response["error_message"], function_response["error_details"]
                        
                except json.JSONDecodeError:
                    return None, False, "LLM did not call validation function or return valid JSON", None
        
        except Exception as e:
            logger.info(f"❌ Error in iteration {iterations}: {e}")
            traceback.print_exc()
            return None, False, f"Function calling error: {str(e)}", {
                'error_type': 'FunctionCallingError',
                'error': str(e)
            }
    
    logger.info(f"⚠️ Max iterations ({max_iterations}) reached")
    return None, False, f"Max iterations reached without valid modifications", None