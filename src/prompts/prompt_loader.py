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
    
# Global instance for easy access
prompt_loader = PromptLoader()