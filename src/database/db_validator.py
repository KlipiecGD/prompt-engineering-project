import psycopg2
from psycopg2 import sql, errors
from typing import Optional

class PostgreSQLValidator:
    """Validates generated data by attempting to insert it into PostgreSQL."""
    def __init__(self, host: str, port: int, database: str, user: str, password: str):
        """
        Initialize PostgreSQL connection.
        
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
    
    def connect(self):
        """Establish connection to PostgreSQL."""
        try:
            self.conn = psycopg2.connect(**self.connection_params)
            self.cursor = self.conn.cursor()
            return True
        except Exception as e:
            print(f"Connection error: {e}")
            return False
    
    def disconnect(self):
        """Close PostgreSQL connection."""
        if self.cursor:
            self.cursor.close()
        if self.conn:
            self.conn.close()
    
    def create_schema_from_ddl(self, ddl_schema: str) -> tuple[bool, Optional[str]]:
        """
        Create database schema from DDL.
        
        Args:
            ddl_schema (str): DDL schema string
            
        Returns:
            Tuple of (success: bool, error_message: Optional[str])
        """
        try:
            # Drop existing tables first (in reverse order to handle foreign keys)
            self.cursor.execute("""
                SELECT tablename FROM pg_tables 
                WHERE schemaname = 'public'
            """)
            tables = self.cursor.fetchall()
            
            for table in tables:
                self.cursor.execute(f"DROP TABLE IF EXISTS {table[0]} CASCADE")
            
            # Execute DDL
            self.cursor.execute(ddl_schema)
            self.conn.commit()
            return True, None
        except Exception as e:
            self.conn.rollback()
            return False, str(e)
    
    def insert_data_with_validation(
        self, 
        generated_data: dict[str, list[dict]]
    ) -> tuple[bool, Optional[str], Optional[dict]]:
        """
        Validate generated data by inserting it into PostgreSQL.
        
        Args:
            generated_data (dict[str, list[dict]]): Dictionary with table names as keys and list of records as values

        Returns:
            Tuple of (success: bool, error_message: Optional[str], error_details: Optional[dict])
        """
        # Get actual table names from database (case-insensitive mapping)
        try:
            self.cursor.execute("""
                SELECT tablename FROM pg_tables 
                WHERE schemaname = 'public'
            """)
            actual_tables = {table[0].lower(): table[0] for table in self.cursor.fetchall()}
            # print(f"Available tables in database: {list(actual_tables.values())}")
            # print(f"Tables in generated data: {list(generated_data.keys())}")
        except Exception as e:
            return False, f"Error fetching table list: {str(e)}", {
                'error_type': 'DatabaseError',
                'error': str(e)
            }
        
        # Begin transaction
        try:
            self.cursor.execute("BEGIN")
            
            # Insert data table by table
            for table_name, rows in generated_data.items():
                # Find the actual table name (case-insensitive lookup)
                table_name_lower = table_name.lower()
                actual_table_name = actual_tables.get(table_name_lower)
                
                if not actual_table_name:
                    self.conn.rollback()
                    return False, f"Table '{table_name}' does not exist in database", {
                        'table': table_name,
                        'row_index': 0,
                        'row_data': {},
                        'error_type': 'TableNotFound',
                        'error': f"Available tables: {list(actual_tables.values())}"
                    }
                
                for row_index, row_data in enumerate(rows):
                    try:
                        # Build INSERT statement with actual table name
                        columns = list(row_data.keys())
                        values = [row_data[col] for col in columns]
                        
                        insert_query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                            sql.Identifier(actual_table_name),
                            sql.SQL(', ').join(map(sql.Identifier, columns)),
                            sql.SQL(', ').join(sql.Placeholder() * len(values))
                        )
                        
                        self.cursor.execute(insert_query, values)
                    
                    except errors.UniqueViolation as e:
                        self.conn.rollback()
                        return False, f"Unique constraint violation in table '{table_name}'", {
                            'table': table_name,
                            'row_index': row_index,
                            'row_data': row_data,
                            'error_type': 'UniqueViolation',
                            'error': str(e)
                        }
                    
                    except errors.ForeignKeyViolation as e:
                        self.conn.rollback()
                        return False, f"Foreign key constraint violation in table '{table_name}'", {
                            'table': table_name,
                            'row_index': row_index,
                            'row_data': row_data,
                            'error_type': 'ForeignKeyViolation',
                            'error': str(e)
                        }
                    
                    except errors.NotNullViolation as e:
                        self.conn.rollback()
                        return False, f"NOT NULL constraint violation in table '{table_name}'", {
                            'table': table_name,
                            'row_index': row_index,
                            'row_data': row_data,
                            'error_type': 'NotNullViolation',
                            'error': str(e)
                        }
                    
                    except errors.CheckViolation as e:
                        self.conn.rollback()
                        return False, f"Check constraint violation in table '{table_name}'", {
                            'table': table_name,
                            'row_index': row_index,
                            'row_data': row_data,
                            'error_type': 'CheckViolation',
                            'error': str(e)
                        }
                    
                    except errors.DataError as e:
                        self.conn.rollback()
                        return False, f"Data type error in table '{table_name}'", {
                            'table': table_name,
                            'row_index': row_index,
                            'row_data': row_data,
                            'error_type': 'DataError',
                            'error': str(e)
                        }
                    
                    except Exception as e:
                        self.conn.rollback()
                        return False, f"Error inserting into table '{table_name}'", {
                            'table': table_name,
                            'row_index': row_index,
                            'row_data': row_data,
                            'error_type': 'GeneralError',
                            'error': str(e)
                        }
            
            # If we got here, all inserts succeeded
            self.conn.commit()
            return True, None, None
        
        except Exception as e:
            self.conn.rollback()
            return False, f"Transaction error: {str(e)}", {
                'error_type': 'TransactionError',
                'error': str(e)
            }