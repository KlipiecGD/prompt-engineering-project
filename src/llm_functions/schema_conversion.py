from google.genai.types import GenerateContentConfig

from src.prompts.prompt_loader import prompt_loader
from src.client.client_setup import get_client
from src.database.db_validator import get_postgresql_validator
from src.config.config import config
from src.logging.logger import logger

client = get_client()
db_validator = get_postgresql_validator()

def convert_schema(ddl_schema: str) -> tuple[str, bool]:
    """
    Convert a given DDL schema into PostgreSQL format using a specialized LLM.

    Args:
        ddl_schema (str): The input DDL schema to be converted.

    Returns:
        tuple[str, bool]: (converted_schema, was_converted)
            - converted_schema: The converted PostgreSQL DDL schema
            - was_converted: True if conversion was needed, False otherwise

    """
    if not db_validator.connect():
        logger.error("Failed to connect to PostgreSQL database for validation.")
        return None, True
    
    system_prompt = prompt_loader.get_schema_conversion_system_prompt()
    conversion_prompt = prompt_loader.get_schema_conversion_prompt(ddl_schema)

    iteration = 0
    max_iterations = config.schema_conversion.get("max_retries", 5)

    while iteration < max_iterations:
        iteration += 1
        logger.info(f"Schema conversion attempt {iteration} of {max_iterations}.")

        response = client.models.generate_content(
            model=config.model['name'],
            contents=conversion_prompt,
            config=GenerateContentConfig(
                temperature=config.schema_conversion['temperature'],
                max_output_tokens=config.schema_conversion['max_tokens'],
                top_p=config.schema_conversion['top_p'],
                top_k=config.schema_conversion['top_k'],
                system_instruction=system_prompt
        )
        )

        if prompt_loader.get_no_conversion_needed_message().strip().lower() in response.text.strip().lower():
            logger.info("DDL schema is already in PostgreSQL format. No conversion needed.")
            return ddl_schema, False
        
        try:
            success, error_message = db_validator.create_schema_from_ddl(response.text.strip())
            if success:
                logger.info("DDL schema converted and validated successfully.")
                db_validator.drop_tables_from_schema(response.text.strip())
                logger.info("Temporary tables dropped after validation.")
                return response.text.strip(), True
            else:
                logger.warning(f"Validation failed: {error_message}. Retrying conversion...")
                conversion_prompt = prompt_loader.get_schema_conversion_prompt_with_feedback(
                    ddl_schema, error_message
                )
        except Exception as e:
            logger.error(f"Exception during validation: {str(e)}. Retrying conversion...")
            conversion_prompt = prompt_loader.get_schema_conversion_prompt_with_exception(
                ddl_schema, str(e)
            )

    logger.error("Maximum conversion attempts reached. Conversion failed.")
    return None, True