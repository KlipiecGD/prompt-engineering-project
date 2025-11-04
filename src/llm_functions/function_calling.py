from typing import Any, Optional
from google.genai.types import Tool, FunctionDeclaration
from google import genai
from google.genai.types import GenerateContentConfig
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
        dict with validation result, error message, error details, and suggestion.
    """
    if not validator:
        return {
            "valid": False,
            "error_message": "Database validator not available",
            "error_details": {},
            "suggestion": "Internal error - validator not initialized"
        }
    
    # Perform validation
    is_valid, error_message, error_details = validator.insert_data_with_validation(data)

    if is_valid:
        return {
            "valid": True,
            "error_message": None,
            "error_details": None,
            "suggestion": "Data is valid and has been successfully inserted!"
        }
    else:
        # Enhanced error formatting for LLM
        suggestion = "Please fix the validation errors and regenerate the data.\n\n"
        
        if error_details:
            error_type = error_details.get('error_type', 'Unknown')
            table = error_details.get('table', 'Unknown')
            row_index = error_details.get('row_index', 0)
            row_data = error_details.get('row_data', {})
            error = error_details.get('error', '')
            
            # Extract specific column information from PostgreSQL error
            if error_type == 'ForeignKeyViolation':
                # Try to extract constraint details
                error_str = error_details.get('error', '')
                detail = error_details.get('detail', '')
                insertion_order = error_details.get('insertion_order', [])
                
                suggestion += f"FOREIGN KEY ERROR in table '{table}', row {row_index}:\n"
                suggestion += f"Row data: {json.dumps(row_data, indent=2)}\n"
                suggestion += f"PostgreSQL error: {error_str}\n"
                if detail:
                    suggestion += f"Detail: {detail}\n"
                if insertion_order:
                    suggestion += f"\nTables were inserted in this order: {insertion_order}\n"
                suggestion += "\n"
                suggestion += "❌ The foreign key value in this row doesn't exist in the parent table!\n\n"
                suggestion += "Action required:\n"
                suggestion += "1. Check which foreign key column is causing the error (see Detail above)\n"
                suggestion += "2. Verify that the foreign key value matches a PRIMARY KEY in the parent table\n"
                suggestion += "3. Make sure you generated the parent table data first\n"
                suggestion += "4. Check that the value you're referencing actually exists\n"
                suggestion += "\nExample: If employee_id=5 fails, make sure there's an employee with employee_id=5\n"
                
            elif error_type == 'NotNullViolation':
                suggestion += f"NOT NULL ERROR in table '{table}', row {row_index}:\n"
                suggestion += f"Row data: {json.dumps(row_data, indent=2)}\n"
                suggestion += f"PostgreSQL error: {error}\n\n"
                suggestion += "Action required:\n"
                suggestion += "1. Identify which column is missing a value\n"
                suggestion += "2. Provide a valid non-NULL value for that column\n"
                
            elif error_type == 'UniqueViolation':
                suggestion += f"UNIQUE CONSTRAINT ERROR in table '{table}', row {row_index}:\n"
                suggestion += f"Row data: {json.dumps(row_data, indent=2)}\n"
                suggestion += f"PostgreSQL error: {error}\n\n"
                suggestion += "Action required:\n"
                suggestion += "1. Ensure all values for UNIQUE/PRIMARY KEY columns are distinct\n"
                suggestion += "2. Check for duplicate values in the current dataset\n"
                
            elif error_type == 'CheckViolation':
                suggestion += f"CHECK CONSTRAINT ERROR in table '{table}', row {row_index}:\n"
                suggestion += f"Row data: {json.dumps(row_data, indent=2)}\n"
                suggestion += f"PostgreSQL error: {error}\n\n"
                suggestion += "Action required:\n"
                suggestion += "1. Review the CHECK constraint definition in the DDL\n"
                suggestion += "2. Ensure values satisfy the constraint condition\n"
                
            elif error_type == 'DataError':
                suggestion += f"DATA TYPE ERROR in table '{table}', row {row_index}:\n"
                suggestion += f"Row data: {json.dumps(row_data, indent=2)}\n"
                suggestion += f"PostgreSQL error: {error}\n\n"
                suggestion += "Action required:\n"
                suggestion += "1. Check data types in the DDL schema\n"
                suggestion += "2. Ensure dates are in YYYY-MM-DD format\n"
                suggestion += "3. Ensure numbers match precision/scale requirements\n"
        
        return {
            "valid": False,
            "error_message": error_message,
            "error_details": error_details,
            "suggestion": suggestion
        }

def validate_modified_data(modified_tables: dict[str, list[dict[str, Any]]], validator: PostgreSQLValidator, current_data: dict[str, Any]) -> dict[str, Any]:
    """
    Validates modified data with enhanced error reporting.
    """
    if not validator:
        return {
            "valid": False,
            "error_message": "Database validator not available",
            "error_details": {},
            "current_database_state": {},
            "suggestion": "Internal error - validator not initialized"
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
            "current_database_state": current_data,
            "suggestion": "Modifications are valid and have been successfully applied!"
        }
    else:
        # Enhanced error formatting
        suggestion = "Please fix the validation errors in your modifications.\n\n"
        
        if error_details:
            error_type = error_details.get('error_type', 'Unknown')
            table = error_details.get('table', 'Unknown')
            row_index = error_details.get('row_index', 0)
            row_data = error_details.get('row_data', {})
            error = error_details.get('error', '')
            
            if error_type == 'ForeignKeyViolation':
                suggestion += f"FOREIGN KEY ERROR in modified table '{table}', row {row_index}:\n"
                suggestion += f"Row data: {json.dumps(row_data, indent=2)}\n"
                suggestion += f"PostgreSQL error: {error}\n\n"
                suggestion += "Action required:\n"
                suggestion += "1. Check if the foreign key references an unmodified table\n"
                suggestion += "2. Ensure referenced values exist in parent tables\n"
                suggestion += "3. If parent data was modified, include it in modified_tables\n"
                suggestion += f"\nCurrent database state:\n{json.dumps(current_data, indent=2)}\n"
                
            elif error_type == 'NotNullViolation':
                suggestion += f"NOT NULL ERROR in modified table '{table}', row {row_index}:\n"
                suggestion += f"Row data: {json.dumps(row_data, indent=2)}\n"
                suggestion += f"PostgreSQL error: {error}\n\n"
                
            elif error_type == 'UniqueViolation':
                suggestion += f"UNIQUE CONSTRAINT ERROR in modified table '{table}', row {row_index}:\n"
                suggestion += f"Row data: {json.dumps(row_data, indent=2)}\n"
                suggestion += f"PostgreSQL error: {error}\n\n"
        
        return {
            "valid": False,
            "error_message": error_message,
            "error_details": error_details,
            "current_database_state": current_data,
            "suggestion": suggestion
        }


# ============================================================================
# FUNCTION DECLARATIONS AND TOOLS FOR FUNCTION CALLING
# ============================================================================

validation_function_declaration = FunctionDeclaration(
    name="validate_synthetic_data",
    description="Validates generated synthetic data by attempting to insert it into PostgreSQL database. Checks all constraints (NOT NULL, UNIQUE, CHECK, FOREIGN KEY) and verifies referential integrity.",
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


# ============================================================================
# GENERATION WITH FUNCTION CALLING
# ============================================================================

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
        client (genai.Client): Gemini client instance
        validator (PostgreSQLValidator): Database validator instance
        ddl_schema (str): DDL schema string
        user_instructions (str): Additional instructions from user
        num_rows (int): Number of rows to generate per table
        temperature (float): Generation temperature
        max_tokens (int): Maximum output tokens
    Returns:
        tuple containing:
        - generated data (dict) or None if failed
        - success flag (bool)
        - error message (str) if failed
        - error details (dict) if failed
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
If validation fails, analyze the error details and suggestion, then regenerate the data with corrections again using the function calling approach.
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
            # Generate with function calling enabled -
            response = client.models.generate_content(
                model=config.model['name'],
                contents=messages,
                config=GenerateContentConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                    tools=[validation_tool],  # Pass the Tool object
                    system_instruction=SYSTEM_PROMPT,
                    safety_settings=SAFETY_SETTINGS
                )
            )
            
            # Check response structure
            if not response.candidates or not response.candidates[0].content.parts:
                logger.info(f"⚠️ Empty or malformed response from LLM")
                logger.info(f"Response: {response}")
                return None, False, "Empty response from LLM", None
            
            # Check if LLM wants to call a function
            part = response.candidates[0].content.parts[0]
            if hasattr(part, 'function_call') and part.function_call:
                function_call = part.function_call

                logger.info(f"📞 LLM calling: {function_call.name}")

                if function_call.name == "validate_synthetic_data":
                    # Extract data and call the actual Python function
                    data_to_validate = dict(function_call.args["data"])
                    logger.info(f"📊 Validating tables: {list(data_to_validate.keys())}")
                    
                    # Call the actual validation function
                    function_response = validate_synthetic_data(data_to_validate, validator)
                    
                    if function_response["valid"]:
                        logger.info("✅ Validation successful!")
                        return data_to_validate, True, None, None
                    else:
                        logger.info(f"❌ Validation failed: {function_response['error_message']}")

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
                        
                        # Recreate schema for next attempt
                        validator.create_schema_from_ddl(ddl_schema)
                        continue
            
            else:
                # LLM provided text response
                if hasattr(part, 'text') and part.text:
                    response_text = part.text
                    logger.info(f"💬 LLM response (no function call): {response_text[:200]}...")
                    
                    try:
                        final_data = json.loads(response_text)
                        function_response = validate_synthetic_data(final_data, validator)
                        
                        if function_response["valid"]:
                            return final_data, True, None, None
                        else:
                            return final_data, False, function_response["error_message"], function_response["error_details"]
                            
                    except json.JSONDecodeError:
                        return None, False, "LLM did not call validation function or return valid JSON", None
                else:
                    logger.info(f"⚠️ Unexpected response part structure: {part}")
                    return None, False, "Unexpected response structure from LLM", None
        
        except Exception as e:
            logger.info(f"❌ Error in iteration {iterations}: {e}")
            import traceback
            traceback.print_exc()
            return None, False, f"Function calling error: {str(e)}", {
                'error_type': 'FunctionCallingError',
                'error': str(e)
            }
    
    logger.info(f"⚠️ Max iterations ({max_iterations}) reached")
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
        client (genai.Client): Gemini client instance
        validator (PostgreSQLValidator): Database validator instance
        ddl_schema (str): DDL schema string
        user_feedback (str): User's modification instructions
        temperature (float): Generation temperature
        max_tokens (int): Maximum output tokens
    Returns:
        tuple containing:
        - modified data (dict) or None if failed
        - success flag (bool)
        - error message (str) if failed
        - error details (dict) if failed    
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
If validation fails, analyze the error details and suggestion, then regenerate with corrections, again using function calling.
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
            # Generate with function calling enabled 
            response = client.models.generate_content(
                model=config.model['name'],
                contents=messages,
                config=GenerateContentConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                    tools=[modification_validation_tool],  # Pass the Tool object
                    system_instruction=SYSTEM_PROMPT,
                    safety_settings=SAFETY_SETTINGS
                )
            )
            
            # Check response structure
            if not response.candidates or not response.candidates[0].content.parts:
                logger.info(f"⚠️ Empty or malformed response from LLM")
                logger.info(f"Response: {response}")
                return None, False, "Empty response from LLM", None
            
            # Check if LLM wants to call a function
            part = response.candidates[0].content.parts[0]
            if hasattr(part, 'function_call') and part.function_call:
                function_call = part.function_call

                logger.info(f"📞 LLM calling: {function_call.name}")

                if function_call.name == "validate_modified_data":
                    # Extract modified tables and call the actual Python function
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
                        continue
            
            else:
                # LLM provided text response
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