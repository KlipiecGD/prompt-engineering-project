import yaml
import json
from pathlib import Path
from typing import Any

from src.config.config import config


class PromptLoader:
    """Loads and manages prompts from YAML configuration file."""
    
    def __init__(self, yaml_path: str = "src/prompts/prompts.yaml"):
        """
        Initialize the prompt loader.
        
        Args:
            yaml_path (str): Path to the prompts YAML file
        """
        self.yaml_path = Path(yaml_path)
        self._prompts = self._load_yaml()
        
    def _load_yaml(self) -> dict[str, Any]:
        """
        Load the YAML file and return its contents.
        Returns:
            dict: Parsed YAML content
        """
        try:
            with open(self.yaml_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            raise FileNotFoundError(f"Prompts file not found: {self.yaml_path}")
        except yaml.YAMLError as e:
            raise ValueError(f"Error parsing YAML file: {e}")
    
    # ========================================================================
    # DATA GENERATION PROMPTS (JSON-based)
    # ========================================================================
    
    def get_data_generation_system_prompt(self) -> str:
        """
        Get the system prompt for data generation.
            
        Returns:
            str: Formatted system prompt
        """
        return self._prompts['data_generation']['system_prompt'].format(
            invalid_user_message=self.get_invalid_user_message()
        )
    
    def get_data_generation_prompt(
        self,
        ddl_schema: str,
        user_instructions: str,
        num_rows: int = None
    ) -> str:
        """
        Get the data generation prompt.
        
        Args:
            ddl_schema (str): The DDL schema
            user_instructions (str): User's instructions
            num_rows (int): Number of rows to generate
            
        Returns:
            str: Formatted prompt
        """
        if num_rows is None:
            num_rows = config.generation['default_num_rows']
        
        if num_rows < config.generation['num_rows_min'] or \
           num_rows > config.generation['num_rows_max']:
            num_rows = config.generation['default_num_rows']
        
        if not user_instructions:
            user_instructions = self._prompts['defaults']['default_user_instructions']
        
        return self._prompts['data_generation']['generation_prompt'].format(
            ddl_schema=ddl_schema,
            num_rows=num_rows,
            user_instructions=user_instructions,
            illogical_instructions=self.get_illogical_instructions_message()
        )
    
    def get_data_modification_prompt(
        self,
        all_tables_data: dict,
        ddl_schema: str,
        user_feedback: str
    ) -> str:
        """
        Get the data modification prompt.
        
        Args:
            all_tables_data (dict): Current database data
            ddl_schema (str): The DDL schema
            user_feedback (str): User's modification request
            
        Returns:
            str: Formatted prompt
        """
        return self._prompts['data_generation']['modification_prompt'].format(
            ddl_schema=ddl_schema,
            all_tables_data=json.dumps(all_tables_data, indent=2),
            user_feedback=user_feedback,
            illogical_instructions=self.get_illogical_instructions_message()
        )
    
        # ========================================================================
    # FUNCTION CALLING PROMPTS
    # ========================================================================
    
    def get_function_calling_generation_instruction(self) -> str:
        """
        Get the function calling instruction for data generation.
        Returns:
            str: Function calling generation instruction
        """
        return self._prompts['function_calling']['generation_instruction']
    
    def get_function_calling_modification_instruction(self) -> str:
        """
        Get the function calling instruction for data modification.
        Returns:
            str: Function calling modification instruction
        """
        return self._prompts['function_calling']['modification_instruction']
    
    def get_malformed_function_call_json_feedback(self) -> str:
        """
        Get the malformed function call feedback for JSON validation.
        Returns:
            str: Malformed function call JSON feedback
        """
        return self.get_feedback_message('malformed_function_call_json')
    
    def get_malformed_function_call_modification_feedback(self) -> str:
        """
        Get the malformed function call feedback for modification validation.
        Returns:
            str: Malformed function call modification feedback
        """
        return self.get_feedback_message('malformed_function_call_modification')
    
    def get_validation_reminder_feedback(self) -> str:
        """
        Get the validation reminder feedback.
        Returns:
            str: Validation reminder feedback
        """
        return self.get_feedback_message('validation_reminder')
    
    def get_modification_validation_reminder_feedback(self) -> str:
        """
        Get the modification validation reminder feedback.
        Returns:
            str: Modification validation reminder feedback
        """
        return self.get_feedback_message('modification_validation_reminder')
    
    def get_function_calling_validation_error_feedback(
        self,
        error_message: str,
        error_details: dict,
        generated_data: dict
    ) -> str:
        """
        Get error feedback for function calling validation failures.
        
        Args:
            error_message (str): High-level error message
            error_details (dict): Detailed error information
            generated_data (dict): The data that caused the error
            
        Returns:
            str: Formatted error feedback
        """
        return self._prompts['function_calling']['error_feedback']['validation'].format(
            error_message=error_message,
            table=error_details.get('table', 'Unknown'),
            row_index=error_details.get('row_index', 'Unknown'),
            error_type=error_details.get('error_type', 'Unknown'),
            pg_error=error_details.get('error', 'Unknown'),
            row_data=json.dumps(error_details.get('row_data', {}), indent=2),
            generated_data=json.dumps(generated_data, indent=2)
        )
    
    def get_function_calling_modification_error_feedback(
        self,
        error_message: str,
        error_details: dict,
        modified_tables: dict,
        current_data: dict
    ) -> str:
        """
        Get error feedback for function calling modification validation failures.
        
        Args:
            error_message (str): High-level error message
            error_details (dict): Detailed error information
            modified_tables (dict): The modified tables that caused the error
            current_data (dict): Current database state
            
        Returns:
            str: Formatted error feedback
        """
        return self._prompts['function_calling']['error_feedback']['modification_validation'].format(
            error_message=error_message,
            table=error_details.get('table', 'Unknown'),
            row_index=error_details.get('row_index', 'Unknown'),
            error_type=error_details.get('error_type', 'Unknown'),
            pg_error=error_details.get('error', 'Unknown'),
            row_data=json.dumps(error_details.get('row_data', {}), indent=2),
            current_data=json.dumps(current_data, indent=2),
            modified_tables=json.dumps(modified_tables, indent=2)
        )
    
    # ========================================================================
    # VALIDATION LOOP PROMPTS
    # ========================================================================
    
    def get_validation_generation_error_feedback(
        self,
        error_message: str,
        error_details: dict,
        generated_data: dict
    ) -> str:
        """
        Get error feedback for validation loop generation failures.
        
        Args:
            error_message (str): High-level error message
            error_details (dict): Detailed error information
            generated_data (dict): The data that caused the error
            
        Returns:
            str: Formatted error feedback
        """
        return self._prompts['validation']['error_feedback']['generation'].format(
            error_message=error_message,
            table=error_details.get('table', 'Unknown'),
            row_index=error_details.get('row_index', 'Unknown'),
            error_type=error_details.get('error_type', 'Unknown'),
            error=error_details.get('error', 'Unknown'),
            row_data=json.dumps(error_details.get('row_data', {}), indent=2),
            generated_data=json.dumps(generated_data, indent=2)
        )
    
    def get_validation_modification_error_feedback(
        self,
        error_message: str,
        error_details: dict,
        modified_tables: dict,
        current_data: dict
    ) -> str:
        """
        Get error feedback for validation loop modification failures.
        
        Args:
            error_message (str): High-level error message
            error_details (dict): Detailed error information
            modified_tables (dict): The modified tables that caused the error
            current_data (dict): Current database state
            
        Returns:
            str: Formatted error feedback
        """
        return self._prompts['validation']['error_feedback']['modification'].format(
            error_message=error_message,
            table=error_details.get('table', 'Unknown'),
            row_index=error_details.get('row_index', 'Unknown'),
            error_type=error_details.get('error_type', 'Unknown'),
            error=error_details.get('error', 'Unknown'),
            row_data=json.dumps(error_details.get('row_data', {}), indent=2),
            current_data=json.dumps(current_data, indent=2),
            modified_tables=json.dumps(modified_tables, indent=2)
        )
    
    def get_validation_json_decode_error_feedback(self, error: str) -> str:
        """
        Get error feedback for JSON decode errors.
        
        Args:
            error (str): JSON decode error message
            
        Returns:
            str: Formatted error feedback
        """
        return self._prompts['validation']['error_feedback']['json_decode'].format(
            error=error
        )
    
    # ========================================================================
    # SQL GENERATION PROMPTS
    # ========================================================================
    
    def get_sql_generation_system_prompt(self) -> str:
        """
        Get the system prompt for SQL generation.
            
        Returns:
            str: Formatted system prompt
        """
        return self._prompts['sql_generation']['system_prompt'].format(
            invalid_user_message=self.get_invalid_user_message()
        )
    
    def get_sql_generation_prompt(
        self,
        ddl_schema: str,
        user_instructions: str,
        num_rows: int = None
    ) -> str:
        """
        Get the SQL generation prompt.
        
        Args:
            ddl_schema (str): The DDL schema
            user_instructions (str): User's instructions
            num_rows (int): Number of rows to generate
            
        Returns:
            str: Formatted prompt
        """
        if num_rows is None:
            num_rows = config.generation['default_num_rows']
        
        if num_rows < config.generation['num_rows_min'] or \
           num_rows > config.generation['num_rows_max']:
            num_rows = config.generation['default_num_rows']
        
        if not user_instructions:
            user_instructions = self._prompts['defaults']['default_user_instructions']
        
        return self._prompts['sql_generation']['generation_prompt'].format(
            ddl_schema=ddl_schema,
            num_rows=num_rows,
            user_instructions=user_instructions,
            illogical_instructions=self.get_illogical_instructions_message()
        )
    
    def get_sql_modification_prompt(
        self,
        all_tables_data: dict,
        ddl_schema: str,
        user_feedback: str
    ) -> str:
        """
        Get the SQL modification prompt.
        
        Args:
            all_tables_data (dict): Current database data
            ddl_schema (str): The DDL schema
            user_feedback (str): User's modification request
            
        Returns:
            str: Formatted prompt
        """
        return self._prompts['sql_generation']['modification_prompt'].format(
            ddl_schema=ddl_schema,
            all_tables_data=json.dumps(all_tables_data, indent=2),
            user_feedback=user_feedback,
            illogical_instructions=self.get_illogical_instructions_message()
        )
    
    def get_sql_generation_error_feedback(
        self,
        function_response: dict,
        sql_queries: str
    ) -> str:
        """
        Get error feedback for SQL generation failures.
        
        Args:
            function_response (dict): Error response from function
            sql_queries (str): The SQL queries that failed
            
        Returns:
            str: Formatted error feedback
        """
        error_details = function_response.get("error_details", {})
        error_message = function_response.get("error_message", "Unknown error")
        
        return self._prompts['sql_generation']['error_feedback']['generation'].format(
            error_message=error_message,
            query_index=error_details.get('query_index', 'Unknown'),
            error_type=error_details.get('error_type', 'Unknown'),
            pg_error=error_details.get('error', 'Unknown'),
            query=error_details.get('query', 'Unknown'),
            sql_queries=sql_queries
        )
    
    def get_sql_modification_error_feedback(
        self,
        function_response: dict,
        sql_queries: str,
        current_data: dict
    ) -> str:
        """
        Get error feedback for SQL modification failures.
        
        Args:
            function_response (dict): Error response from function
            sql_queries (str): The SQL queries that failed
            current_data (dict): Current database state
            
        Returns:
            str: Formatted error feedback
        """
        error_details = function_response.get("error_details", {})
        
        return self._prompts['sql_generation']['error_feedback']['modification'].format(
            error_message=function_response.get("error_message", "Unknown error"),
            query_index=error_details.get('query_index', 'Unknown'),
            error_type=error_details.get('error_type', 'Unknown'),
            pg_error=error_details.get('error', 'Unknown'),
            query=error_details.get('query', 'Unknown'),
            current_data=json.dumps(current_data, indent=2),
            sql_queries=sql_queries
        )
    
    # ========================================================================
    # CHAT PROMPTS
    # ========================================================================
    
    def get_chat_system_prompt(self) -> str:
        """
        Get the chat system prompt.
            
        Returns:
            str: Formatted system prompt
        """
        return self._prompts['chat']['system_prompt'].format(
            editing_instructions=self.get_editing_instructions_message(),
            invalid_user_message=self.get_invalid_user_message()
        )
    
    def get_chat_system_context(self, ddl_schema: str) -> str:
        """
        Get the chat system context with schema.
        
        Args:
            ddl_schema (str): The DDL schema
            
        Returns:
            str: Formatted system context
        """
        return self._prompts['chat']['system_context'].format(
            ddl_schema=ddl_schema
        )
    
    def get_chat_sql_generation_system_prompt(self) -> str:
        """Get the SQL generation system prompt for chat."""
        return self._prompts['chat']['sql_generation']['system_prompt']
    
    def get_chat_sql_simple_system_prompt(self) -> str:
        """Get the simple SQL generation system prompt."""
        return self._prompts['chat']['sql_generation']['simple_sql_system_prompt']
    
    def get_chat_sql_initial_prompt(
        self,
        user_query: str,
        ddl_schema: str
    ) -> str:
        """
        Get initial SQL generation prompt.
        
        Args:
            user_query (str): User's question
            ddl_schema (str): The DDL schema
            
        Returns:
            str: Formatted prompt
        """
        return self._prompts['chat']['sql_generation']['initial_sql_prompt'].format(
            user_query=user_query,
            ddl_schema=ddl_schema
        )
    
    def get_chat_sql_error_response_prompt(
        self,
        error: str,
    ) -> str:
        """
        Get error response prompt for SQL generation failures.
        
        Args:
            error (str): Error message
        Returns:
            str: Formatted error response prompt
        """        
        return self._prompts['chat']['sql_generation']['error_response'].format(
            error=error
        )

    
    def get_chat_sql_for_plot_prompt(
        self,
        user_query: str,
        ddl_schema: str
    ) -> str:
        """
        Get SQL generation prompt for plotting.
        
        Args:
            user_query (str): User's visualization request
            ddl_schema (str): The DDL schema
            
        Returns:
            str: Formatted prompt
        """
        return self._prompts['chat']['sql_generation']['sql_for_plot_prompt'].format(
            user_query=user_query,
            ddl_schema=ddl_schema
        )
    
    def get_plot_generation_system_prompt(self) -> str:
        """Get the plot generation system prompt."""
        return self._prompts['chat']['plot_generation']['system_prompt']
    
    def get_plot_code_generation_prompt(
        self,
        user_query: str,
        ddl_schema: str,
        data_info: str
    ) -> str:
        """
        Get code generation prompt for plotting.
        
        Args:
            user_query (str): User's visualization request
            ddl_schema (str): The DDL schema
            data_info (str): Information about available data
            
        Returns:
            str: Formatted prompt
        """
        return self._prompts['chat']['plot_generation']['code_generation_prompt'].format(
            user_query=user_query,
            ddl_schema=ddl_schema,
            data_info=data_info
        )
    
    # ========================================================================
    # RESPONSES AND FEEDBACK MESSAGES
    # ========================================================================
    
    def get_response(self, key: str) -> str:
        """
        Get a response message.
        
        Args:
            key (str): Response key (invalid_user_message, illogical_instructions, editing_instructions)
            
        Returns:
            str: Response message
        """
        return self._prompts['responses'].get(key, "")
    
    def get_feedback_message(self, key: str) -> str:
        """
        Get a feedback message.
        
        Args:
            key (str): Feedback key (malformed_sql_function_call, sql_modification_reminder, sql_execution_reminder)
            
        Returns:
            str: Feedback message
        """
        return self._prompts['feedback_messages'].get(key, "")
    
    # Convenience methods for commonly used responses
    def get_invalid_user_message(self) -> str:
        """
        Get the invalid user message response.
        Returns:
            str: Invalid user message
        """
        return self.get_response('invalid_user_message')
    
    def get_illogical_instructions_message(self) -> str:
        """
        Get the illogical instructions response.
        Returns:
            str: Illogical instructions message
        """
        return self.get_response('illogical_instructions')
    
    def get_editing_instructions_message(self) -> str:
        """
        Get the editing instructions response.
        Returns:
            str: Editing instructions message
        """
        return self.get_response('editing_instructions')
    
    def get_malformed_sql_function_call_feedback(self) -> str:
        """
        Get the malformed SQL function call feedback.
        Returns:
            str: Malformed SQL function call feedback
        """
        return self.get_feedback_message('malformed_sql_function_call')
    
    def get_sql_modification_reminder_feedback(self) -> str:
        """
        Get the SQL modification reminder feedback.
        Returns:
            str: SQL modification reminder feedback
        """
        return self.get_feedback_message('sql_modification_reminder')
    
    def get_sql_execution_reminder_feedback(self) -> str:
        """
        Get the SQL execution reminder feedback.
        Returns:
            str: SQL execution reminder feedback
        """
        return self.get_feedback_message('sql_execution_reminder')
    
    # =======================================================================
    # RAG
    # =======================================================================
    def get_sql_rag_modification_prompt(
        self,
        relevant_ddl: str,
        relevant_data: str,
        user_feedback: str
    ) -> str:
        """
        Get the RAG SQL modification prompt.
        
        Args:
            relevant_ddl (str): Relevant DDL schema
            relevant_data (str): Relevant current data
            user_feedback (str): User's modification request
            
        Returns:
            str: Formatted prompt
        """
        return self._prompts['rag']['sql_modification_prompt'].format(
            relevant_ddl=relevant_ddl,
            relevant_data=relevant_data,
            user_feedback=user_feedback,
            illogical_instructions=self.get_illogical_instructions_message()
        )
    
    # =======================================================================
    # SQL SCHEMA UPDATE PROMPTS
    # =======================================================================
    def get_sql_schema_update_modification_prompt(
        self,
        all_tables_data: dict,
        ddl_schema: str,
        user_feedback: str
    ) -> str:
        """
        Get the SQL schema update modification prompt.
        
        Args:
            all_tables_data (dict): Current database data
            ddl_schema (str): The DDL schema
            user_feedback (str): User's modification request
            
        Returns:
            str: Formatted prompt
        """
        return self._prompts['sql_schema_update_modification']['sql_modification_prompt'].format(
            ddl_schema=ddl_schema,
            all_tables_data=json.dumps(all_tables_data, indent=2),
            user_feedback=user_feedback,
            illogical_instructions=self.get_illogical_instructions_message()
        )
    
    def get_sql_schema_update_error_feedback(
        self,
        function_response: dict,
        sql_queries: str,
        current_data: dict
    ) -> str:
        """
        Get error feedback for SQL schema update modification failures.
        
        Args:
            function_response (dict): Error response from function
            sql_queries (str): The SQL queries that failed
            current_data (dict): Current database state
        Returns:
            str: Formatted error feedback
        """
        error_details = function_response.get("error_details", {})
        
        return self._prompts['sql_schema_update_modification']['error_feedback']['modification'].format(
            error_message=function_response.get("error_message", "Unknown error"),
            query_index=error_details.get('query_index', 'Unknown'),
            error_type=error_details.get('error_type', 'Unknown'),
            pg_error=error_details.get('error', 'Unknown'),
            query=error_details.get('query', 'Unknown'),
            current_data=json.dumps(current_data, indent=2),
            sql_queries=sql_queries
        )
    
    
# Global instance for easy access
prompt_loader = PromptLoader()
    