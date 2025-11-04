import psycopg2
import pandas as pd
from typing import Optional, Any
from decimal import Decimal
from datetime import date, datetime, time
import os
from dotenv import load_dotenv

from src.logging.logger import logger

load_dotenv()
host = os.getenv("POSTGRES_HOST")
port = os.getenv("POSTGRES_PORT")
database = os.getenv("POSTGRES_DB")
user = os.getenv("POSTGRES_USER")
password = os.getenv("POSTGRES_PASSWORD")


class SQLClient:
    """Client for executing SQL queries against PostgreSQL database."""
    
    def __init__(self, host: str, port: int, database: str, user: str, password: str) -> None:
        """
        Initialize SQL client.
        
        Args:
            host (str): Database host
            port (int): Database port
            database (str): Database name
            user (str): Database user
            password (str): Database password
        """
        self.connection_params = {
            'host': host,
            'port': port,
            'database': database,
            'user': user,
            'password': password
        }
        self.conn = None
        self.cursor = None
    
    def _convert_to_json_serializable(self, value: Any) -> Any:
        """
        Convert PostgreSQL types to JSON-serializable Python types.
        
        Args:
            value (any): Value to convert
        
        Returns:
            JSON-serializable value
        """
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        elif isinstance(value, time):
            return value.isoformat()
        elif isinstance(value, Decimal):
            return float(value)
        elif value is None:
            return None
        else:
            return value
    
    def _convert_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Convert all PostgreSQL types in DataFrame to JSON-serializable types.
        
        Args:
            df (pd.DataFrame): DataFrame with potential PostgreSQL types
        
        Returns:
            pd.DataFrame: DataFrame with converted values
        """
        if df is None or df.empty:
            return df
        
        df = df.copy()
        
        for col in df.columns:
            df[col] = df[col].apply(self._convert_to_json_serializable)
        
        return df
    
    def connect(self) -> bool:
        """
        Establish connection to PostgreSQL.
        
        Returns:
            bool: True if connection is successful, False otherwise
        """
        try:
            if self.conn and not self.conn.closed:
                return True
            
            self.conn = psycopg2.connect(**self.connection_params)
            self.cursor = self.conn.cursor()
            return True
        except Exception as e:
            logger.error(f"Connection error: {e}")
            return False

    def disconnect(self) -> None:
        """Close PostgreSQL connection."""
        if self.cursor:
            self.cursor.close()
        if self.conn:
            self.conn.close()

    def execute(self, sql_query: str) -> tuple[Optional[pd.DataFrame], Optional[str]]:
        """
        Execute SQL query and return results as DataFrame.
        Automatically converts PostgreSQL types to JSON-serializable types.
        
        Args:
            sql_query (str): SQL query string to execute
        
        Returns:
            tuple: Tuple of (result_dataframe, error_message)
            - If successful: (DataFrame, None)
            - If error: (None, error_string)
        """
        try:
            # Ensure connection is active
            if not self.connect():
                return None, "Failed to connect to database"
            
            # Execute query
            self.cursor.execute(sql_query)
            
            # Check if query returns results (SELECT)
            if self.cursor.description:
                # Fetch column names
                columns = [desc[0] for desc in self.cursor.description]
                
                # Fetch all rows
                rows = self.cursor.fetchall()
                
                # Create DataFrame
                df = pd.DataFrame(rows, columns=columns)
                
                # Convert PostgreSQL types to JSON-serializable types
                df = self._convert_dataframe(df)
                
                logger.info(f"Query executed successfully. Rows returned: {len(df)}")
                return df, None
            else:
                # Query doesn't return results (INSERT, UPDATE, DELETE, etc.)
                self.conn.commit()
                return pd.DataFrame(), None
        
        except psycopg2.errors.SyntaxError as e:
            error_msg = f"SQL Syntax Error: {str(e)}"
            logger.error(error_msg)
            self.conn.rollback()
            return None, error_msg
        
        except psycopg2.errors.UndefinedTable as e:
            error_msg = f"Table not found: {str(e)}"
            logger.error(error_msg)
            self.conn.rollback()
            return None, error_msg
        
        except psycopg2.errors.UndefinedColumn as e:
            error_msg = f"Column not found: {str(e)}"
            logger.error(error_msg)
            self.conn.rollback()
            return None, error_msg
        
        except Exception as e:
            error_msg = f"Query execution error: {str(e)}"
            logger.error(error_msg)
            self.conn.rollback()
            return None, error_msg
    
    def get_table_info(self) -> dict[str, list[str]]:
        """
        Get information about tables and their columns.
        
        Returns:
            dict: Dictionary with table names as keys and list of column names as values
        """
        try:
            if not self.connect():
                return {}
            
            self.cursor.execute("""
                SELECT table_name, column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = 'public'
                ORDER BY table_name, ordinal_position
            """)
            
            results = self.cursor.fetchall()
            tables_info = {}
            
            for table_name, column_name, data_type in results:
                if table_name not in tables_info:
                    tables_info[table_name] = []
                tables_info[table_name].append(f"{column_name} ({data_type})")
            
            return tables_info
        
        except Exception as e:
            logger.error(f"Error getting table info: {e}")
            return {}


def get_sql_client() -> SQLClient:
    """
    Setup and return a configured SQLClient instance.
    
    Returns:
        SQLClient: Configured SQLClient instance
    """
    client = SQLClient(
        host=host,
        port=port,
        database=database,
        user=user,
        password=password
    )
    return client