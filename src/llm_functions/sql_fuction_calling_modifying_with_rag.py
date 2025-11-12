from typing import Optional
from google import genai
from google.genai.types import (
    GenerateContentConfig,
    FinishReason,
    Content,
    Part,
    FunctionResponse,
)

from src.config.config import config
from src.config.safety_settings import SAFETY_SETTINGS
from src.prompts.prompt_loader import prompt_loader
from src.database.db_validator import PostgreSQLValidator
from src.logging.logger import logger
from src.tracing.langfuse_client import trace_llm
from src.vector_database.table_retriever import TableRetriever

# Existing function implementations and declarations to avoid redundancy
from src.llm_functions.sql_function_calling import (
    execute_sql_modification_queries,
    sql_modification_tool,
)


@trace_llm("data_modification_with_rag_sql", check_jailbreak=True)
def modify_data_with_rag_sql(
    client: genai.Client,
    validator: PostgreSQLValidator,
    ddl_schema: str,
    user_feedback: str,
    temperature: float,
    max_tokens: int,
    retriever: TableRetriever,
    n_tables: int,
    use_rag: bool = True,
) -> tuple[
    Optional[dict[str, list[dict]]],
    bool,
    Optional[str],
    Optional[dict],
    Optional[list[str]],
    Optional[list[str]],
]:
    """
    Modify data using RAG to select relevant tables.

    Args:
        client (genai.Client): GenAI client instance
        validator (PostgreSQLValidator): Database validator instance
        ddl_schema (str): The FULL DDL schema
        user_feedback (str): User's modification instructions
        temperature (float): LLM temperature
        max_tokens (int): Max tokens for LLM response
        retriever (TableRetriever): TableRetriever instance for RAG
        n_tables (int): Number of relevant tables to retrieve
        use_rag (bool): Whether to use RAG

    Returns:
        tuple: (modified_data, success_flag, error_message, error_details, modified_tables, relevant_tables_found)
    """

    # Fetch current data from database
    current_data = validator.fetch_all_data()
    if not current_data:
        return (
            None,
            False,
            "Failed to fetch current data from database",
            {
                "error_type": "DatabaseFetchError",
                "error": "Could not retrieve current data",
            },
            None,
            None,
        )

    # Retrieve relevant tables using RAG
    if use_rag:
        logger.info(
            f"Using RAG to retrieve {n_tables} relevant tables for modification..."
        )
        retrieval_result = retriever.retrieve_tables(
            query=user_feedback, n_results=n_tables
        )

        relevant_ddl_list = retrieval_result["ddl_schemas"]
        relevant_table_names_normalized = retrieval_result["table_names_normalized"]

        # Log original table names from metadata for debugging
        original_table_names = [
            info["table_name"] for info in retrieval_result["table_info"]
        ]
        logger.debug(f"Retrieved tables (original case): {original_table_names}")
        logger.debug(
            f"Normalized table names (lowercase): {relevant_table_names_normalized}"
        )

        if not relevant_ddl_list:
            logger.warning("No relevant tables found. Using full schema.")
            relevant_ddl = ddl_schema
            relevant_data = current_data
            relevant_table_names = list(current_data.keys())
        else:
            relevant_ddl = "\n\n".join(relevant_ddl_list)

            # Filter current_data using normalized (lowercase) table names
            # current_data keys are lowercase (e.g., 'companies')
            # relevant_table_names_normalized are also lowercase (e.g., 'companies')
            relevant_data = {}
            for normalized_name in relevant_table_names_normalized:
                # Find matching key in current_data (case-insensitive)
                for k, v in current_data.items():
                    if k.lower() == normalized_name:
                        relevant_data[k] = v
                        break

            logger.info(f"Using {len(relevant_data)} relevant tables for modification")
            logger.debug(f"Relevant tables (matched): {list(relevant_data.keys())}")

            # If no tables matched, fall back to full data
            if not relevant_data:
                logger.warning(
                    "No matching tables found in current_data. Using full data."
                )
                logger.debug(f"current_data keys: {list(current_data.keys())}")
                logger.debug(
                    f"normalized search keys: {relevant_table_names_normalized}"
                )
                relevant_data = current_data
                relevant_table_names = list(current_data.keys())
            else:
                relevant_table_names = list(relevant_data.keys())
    else:
        logger.info("RAG disabled. Using full schema.")
        relevant_ddl = ddl_schema
        relevant_data = current_data
        relevant_table_names = list(current_data.keys())

    # Create prompt with relevant tables only
    prompt = prompt_loader.get_sql_rag_modification_prompt(
        relevant_ddl=relevant_ddl,
        relevant_data=relevant_data,
        user_feedback=user_feedback,
    )
    messages = [Content(role="user", parts=[Part(text=prompt)])]

    iterations = 0
    max_iterations = config.generation.get("max_retries", 10)

    logger.info("Starting SQL modification with RAG and function calling...")

    while iterations < max_iterations:
        iterations += 1
        logger.info(f"\n--- Modification Iteration {iterations}/{max_iterations} ---")

        try:
            response = client.models.generate_content(
                model=config.model["name"],
                contents=messages,
                config=GenerateContentConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                    tools=[sql_modification_tool],
                    system_instruction=prompt_loader.get_sql_generation_system_prompt(),
                    safety_settings=SAFETY_SETTINGS,
                ),
            )

            # Handle malformed function calls
            if (
                response.candidates[0].finish_reason
                == FinishReason.MALFORMED_FUNCTION_CALL
            ):
                logger.warning("Malformed function call detected")
                error_msg = prompt_loader.get_malformed_sql_function_call_feedback()
                messages.append(Content(role="user", parts=[Part(text=error_msg)]))
                continue

            if response.candidates[0].finish_reason == FinishReason.SAFETY:
                logger.warning("Response blocked by safety settings")
                return (
                    None,
                    False,
                    "Response blocked by safety settings",
                    None,
                    None,
                    None,
                )

            if not response.candidates or not response.candidates[0].content.parts:
                logger.error("Empty response from LLM")
                logger.debug(f"Response content: {response}")
                return None, False, "Empty response from LLM", None, None, None

            # Check if LLM wants to call a function
            part = response.candidates[0].content.parts[0]
            if hasattr(part, "function_call") and part.function_call:
                function_call = part.function_call
                logger.info(f"LLM calling: {function_call.name}")

                if function_call.name == config.function_calling_sql.get(
                    "modification_name", "execute_sql_modification_queries"
                ):
                    sql_queries = function_call.args["sql_queries"]
                    logger.info(f"Executing SQL modification queries...")
                    logger.debug(f"SQL queries:\n{sql_queries}")

                    # Call the actual execution function
                    function_response = execute_sql_modification_queries(
                        sql_queries, validator, current_data
                    )

                    if function_response["valid"]:
                        logger.info("Modification successful!")
                        final_data = validator.fetch_all_data()
                        modified_tables = function_response.get("modified_tables", [])
                        return (
                            final_data,
                            True,
                            None,
                            None,
                            modified_tables,
                            relevant_table_names,
                        )
                    else:
                        logger.error(
                            f"Modification failed: {function_response['error_message']}"
                        )

                        # Error feedback with relevant schema
                        error_feedback = (
                            prompt_loader.get_sql_modification_error_feedback(
                                function_response=function_response,
                                sql_queries=sql_queries,
                                current_data=relevant_data,
                            )
                        )

                        messages.append(
                            Content(
                                role="model", parts=[Part(function_call=function_call)]
                            )
                        )
                        messages.append(
                            Content(
                                role="user",
                                parts=[
                                    Part(
                                        function_response=FunctionResponse(
                                            name=function_call.name,
                                            response=function_response,
                                        )
                                    )
                                ],
                            )
                        )
                        messages.append(
                            Content(role="user", parts=[Part(text=error_feedback)])
                        )
                        continue

            else:
                if hasattr(part, "text") and part.text:
                    response_text = part.text

                    logger.info(
                        f"LLM response (no function call): {response_text[:200]}..."
                    )
                    if prompt_loader.get_invalid_user_message() in response_text:
                        logger.info("LLM indicated inability to assist further.")
                        return None, False, "User message is invalid.", None, None, None

                    if (
                        prompt_loader.get_illogical_instructions_message()
                        in response_text
                    ):
                        reason = response_text.split(
                            f"{prompt_loader.get_illogical_instructions_message()}"
                        )[1].strip()
                        logger.info(
                            "LLM indicated that user instructions are not logical."
                        )
                        return (
                            None,
                            False,
                            f"User instructions not logical: {reason}",
                            None,
                            None,
                            None,
                        )

                    reminder = prompt_loader.get_sql_modification_reminder_feedback()
                    messages.append(Content(role="model", parts=[part]))
                    messages.append(Content(role="user", parts=[Part(text=reminder)]))
                    continue
                else:
                    logger.error(f"Unexpected response part structure: {part}")
                    return (
                        None,
                        False,
                        "Unexpected response structure",
                        None,
                        None,
                        None,
                    )

        except Exception as e:
            logger.error(f"Error in iteration {iterations}: {e}")
            return (
                None,
                False,
                f"Function calling error: {str(e)}",
                {"error_type": "FunctionCallingError", "error": str(e)},
                None,
                None,
            )

    logger.error(f"Max iterations ({max_iterations}) reached")
    return (
        None,
        False,
        "Max iterations reached without valid modifications",
        None,
        None,
        None,
    )
