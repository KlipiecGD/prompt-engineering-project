import psycopg2
from psycopg2 import sql, errors
from typing import Optional
from decimal import Decimal
from datetime import date, datetime, time
from dotenv import load_dotenv
import os
import re

from src.logging.logger import logger

load_dotenv()
host = os.getenv("POSTGRES_HOST")
port = os.getenv("POSTGRES_PORT")
database = os.getenv("POSTGRES_DB")
user = os.getenv("POSTGRES_USER")
password = os.getenv("POSTGRES_PASSWORD")


class PostgreSQLValidator:
    """Validates generated data by attempting to insert it into PostgreSQL."""

    def __init__(
        self, host: str, port: int, database: str, user: str, password: str
    ) -> None:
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
            "host": host,
            "port": port,
            "database": database,
            "user": user,
            "password": password,
        }
        self.conn = None
        self.cursor = None

    def connect(self) -> bool:
        """
        Establish connection to PostgreSQL.
        Returns:
            bool: True if connection is successful, False otherwise
        """
        try:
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

    def create_schema_from_ddl(self, ddl_schema: str) -> tuple[bool, Optional[str]]:
        """
        Create database schema from DDL.
        Drops ALL existing tables before creating the new schema.

        Args:
            ddl_schema (str): DDL schema string

        Returns:
            tuple: Tuple of (success: bool, error_message: Optional[str])
        """
        try:
            # Drop ALL tables to ensure clean slate
            success, error_msg = self.drop_all_tables()
            if not success:
                return False, f"Failed to drop existing tables: {error_msg}"

            # Execute DDL to create new schema
            self.cursor.execute(ddl_schema)
            self.conn.commit()
            logger.info("Schema created successfully from DDL")
            return True, None
        except Exception as e:
            self.conn.rollback()
            return False, str(e)

    def insert_data_with_validation(
        self, generated_data: dict[str, list[dict]]
    ) -> tuple[bool, Optional[str], Optional[dict]]:
        """
        Validate generated data by inserting it into PostgreSQL.

        Args:
            generated_data (dict[str, list[dict]]): Dictionary with table names as keys and list of records as values

        Returns:
            tuple: Tuple of (success: bool, error_message: Optional[str], error_details: Optional[dict])
        """
        # Get actual table names from database (case-insensitive mapping)
        try:
            self.cursor.execute("""
                SELECT tablename FROM pg_tables 
                WHERE schemaname = 'public'
            """)
            actual_tables = {
                table[0].lower(): table[0] for table in self.cursor.fetchall()
            }

            logger.info(f"Available tables in database: {list(actual_tables.values())}")
            logger.info(f"Tables in generated data: {list(generated_data.keys())}")

        except Exception as e:
            return (
                False,
                f"Error fetching table list: {str(e)}",
                {"error_type": "DatabaseError", "error": str(e)},
            )

        # Begin transaction
        try:
            self.cursor.execute("BEGIN")

            # Temporarily disable foreign key checks for insertion
            self.cursor.execute("SET CONSTRAINTS ALL DEFERRED")

            # Insert data table by table
            for table_name, rows in generated_data.items():
                # Find the actual table name (case-insensitive lookup)
                table_name_lower = table_name.lower()
                actual_table_name = actual_tables.get(table_name_lower)

                if not actual_table_name:
                    self.conn.rollback()
                    return (
                        False,
                        f"Table '{table_name}' does not exist in database",
                        {
                            "table": table_name,
                            "row_index": 0,
                            "row_data": {},
                            "error_type": "TableNotFound",
                            "error": f"Available tables: {list(actual_tables.values())}",
                        },
                    )

                for row_index, row_data in enumerate(rows):
                    try:
                        # Build INSERT statement with actual table name
                        columns = list(row_data.keys())
                        values = [row_data[col] for col in columns]

                        insert_query = sql.SQL(
                            "INSERT INTO {} ({}) VALUES ({})"
                        ).format(
                            sql.Identifier(actual_table_name),
                            sql.SQL(", ").join(map(sql.Identifier, columns)),
                            sql.SQL(", ").join(sql.Placeholder() * len(values)),
                        )

                        self.cursor.execute(insert_query, values)

                    except errors.UniqueViolation as e:
                        self.conn.rollback()
                        return (
                            False,
                            f"Unique constraint violation in table '{table_name}'",
                            {
                                "table": table_name,
                                "row_index": row_index,
                                "row_data": row_data,
                                "error_type": "UniqueViolation",
                                "error": str(e),
                            },
                        )

                    except errors.ForeignKeyViolation as e:
                        self.conn.rollback()
                        return (
                            False,
                            f"Foreign key constraint violation in table '{table_name}'",
                            {
                                "table": table_name,
                                "row_index": row_index,
                                "row_data": row_data,
                                "error_type": "ForeignKeyViolation",
                                "error": str(e),
                            },
                        )

                    except errors.NotNullViolation as e:
                        self.conn.rollback()
                        return (
                            False,
                            f"NOT NULL constraint violation in table '{table_name}'",
                            {
                                "table": table_name,
                                "row_index": row_index,
                                "row_data": row_data,
                                "error_type": "NotNullViolation",
                                "error": str(e),
                            },
                        )

                    except errors.CheckViolation as e:
                        self.conn.rollback()
                        return (
                            False,
                            f"Check constraint violation in table '{table_name}'",
                            {
                                "table": table_name,
                                "row_index": row_index,
                                "row_data": row_data,
                                "error_type": "CheckViolation",
                                "error": str(e),
                            },
                        )

                    except errors.DataError as e:
                        self.conn.rollback()
                        return (
                            False,
                            f"Data type error in table '{table_name}'",
                            {
                                "table": table_name,
                                "row_index": row_index,
                                "row_data": row_data,
                                "error_type": "DataError",
                                "error": str(e),
                            },
                        )

                    except Exception as e:
                        self.conn.rollback()
                        return (
                            False,
                            f"Error inserting into table '{table_name}'",
                            {
                                "table": table_name,
                                "row_index": row_index,
                                "row_data": row_data,
                                "error_type": "GeneralError",
                                "error": str(e),
                            },
                        )

            # If we got here, all inserts succeeded
            self.conn.commit()
            return True, None, None

        except Exception as e:
            self.conn.rollback()
            return (
                False,
                f"Transaction error: {str(e)}",
                {"error_type": "TransactionError", "error": str(e)},
            )

    def fetch_all_data(self) -> Optional[dict[str, list[dict]]]:
        """
        Fetch all data from all tables in the database.

        Returns:
            Dictionary with table names as keys and list of records as values,
            or None if fetch fails
        """
        try:
            # Ensure connection is active
            if not self.conn or self.conn.closed:
                logger.info("Connection closed, reconnecting...")
                if not self.connect():
                    logger.error("Failed to reconnect to database")
                    return None

            # Get all table names
            self.cursor.execute("""
                SELECT tablename FROM pg_tables 
                WHERE schemaname = 'public'
                ORDER BY tablename
            """)
            tables = [row[0] for row in self.cursor.fetchall()]

            if not tables:
                return {}

            all_data = {}

            for table_name in tables:
                # Fetch all rows from table
                self.cursor.execute(
                    sql.SQL("SELECT * FROM {}").format(sql.Identifier(table_name))
                )

                # Get column names
                columns = [desc[0] for desc in self.cursor.description]

                # Fetch all rows and convert to list of dicts
                rows = self.cursor.fetchall()
                table_data = []

                for row in rows:
                    row_dict = {}
                    for col_name, value in zip(columns, row):
                        # Convert non-JSON-serializable types
                        row_dict[col_name] = self._convert_to_json_serializable(value)
                    table_data.append(row_dict)

                all_data[table_name] = table_data

            logger.info(f"Fetched data from {len(all_data)} tables")
            return all_data

        except Exception as e:
            logger.error(f"Error fetching data from database: {e}")
            return None

    def _convert_to_json_serializable(self, value: any) -> any:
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

    def validate_modified_tables(
        self,
        modified_tables: dict[str, list[dict]],
    ) -> tuple[bool, Optional[str], Optional[dict]]:
        """
        Validate modified tables by deleting old data from those tables and inserting new data.
        Other tables remain untouched.

        Args:
            modified_tables (dict[str, list[dict]]): Dictionary with only the modified table names and their new data

        Returns:
            tuple: Tuple of (success: bool, error_message: Optional[str], error_details: Optional[dict])
        """
        try:
            # Get actual table names from database
            self.cursor.execute("""
                SELECT tablename FROM pg_tables 
                WHERE schemaname = 'public'
            """)
            actual_tables = {
                table[0].lower(): table[0] for table in self.cursor.fetchall()
            }

            # Begin transaction
            self.cursor.execute("BEGIN")

            # Temporarily disable foreign key checks for deletion/insertion
            self.cursor.execute("SET CONSTRAINTS ALL DEFERRED")

            # Delete data from modified tables only
            for table_name in modified_tables.keys():
                table_name_lower = table_name.lower()
                actual_table_name = actual_tables.get(table_name_lower)

                if not actual_table_name:
                    self.conn.rollback()
                    return (
                        False,
                        f"Table '{table_name}' does not exist",
                        {
                            "table": table_name,
                            "error_type": "TableNotFound",
                            "error": f"Available tables: {list(actual_tables.values())}",
                        },
                    )

                # Delete all rows from this table
                self.cursor.execute(
                    sql.SQL("DELETE FROM {}").format(sql.Identifier(actual_table_name))
                )
                logger.info(f"Deleted all rows from table: {actual_table_name}")

            # Insert new data into modified tables
            for table_name, rows in modified_tables.items():
                table_name_lower = table_name.lower()
                actual_table_name = actual_tables.get(table_name_lower)

                for row_index, row_data in enumerate(rows):
                    try:
                        columns = list(row_data.keys())
                        values = [row_data[col] for col in columns]

                        insert_query = sql.SQL(
                            "INSERT INTO {} ({}) VALUES ({})"
                        ).format(
                            sql.Identifier(actual_table_name),
                            sql.SQL(", ").join(map(sql.Identifier, columns)),
                            sql.SQL(", ").join(sql.Placeholder() * len(values)),
                        )

                        self.cursor.execute(insert_query, values)

                    except errors.UniqueViolation as e:
                        self.conn.rollback()
                        return (
                            False,
                            f"Unique constraint violation in table '{table_name}'",
                            {
                                "table": table_name,
                                "row_index": row_index,
                                "row_data": row_data,
                                "error_type": "UniqueViolation",
                                "error": str(e),
                            },
                        )

                    except errors.ForeignKeyViolation as e:
                        self.conn.rollback()
                        return (
                            False,
                            f"Foreign key constraint violation in table '{table_name}'",
                            {
                                "table": table_name,
                                "row_index": row_index,
                                "row_data": row_data,
                                "error_type": "ForeignKeyViolation",
                                "error": str(e),
                            },
                        )

                    except errors.NotNullViolation as e:
                        self.conn.rollback()
                        return (
                            False,
                            f"NOT NULL constraint violation in table '{table_name}'",
                            {
                                "table": table_name,
                                "row_index": row_index,
                                "row_data": row_data,
                                "error_type": "NotNullViolation",
                                "error": str(e),
                            },
                        )

                    except errors.CheckViolation as e:
                        self.conn.rollback()
                        return (
                            False,
                            f"Check constraint violation in table '{table_name}'",
                            {
                                "table": table_name,
                                "row_index": row_index,
                                "row_data": row_data,
                                "error_type": "CheckViolation",
                                "error": str(e),
                            },
                        )

                    except errors.DataError as e:
                        self.conn.rollback()
                        return (
                            False,
                            f"Data type error in table '{table_name}'",
                            {
                                "table": table_name,
                                "row_index": row_index,
                                "row_data": row_data,
                                "error_type": "DataError",
                                "error": str(e),
                            },
                        )

                    except Exception as e:
                        self.conn.rollback()
                        return (
                            False,
                            f"Error inserting into table '{table_name}'",
                            {
                                "table": table_name,
                                "row_index": row_index,
                                "row_data": row_data,
                                "error_type": "GeneralError",
                                "error": str(e),
                            },
                        )

            # Commit will check all deferred constraints
            # If we got here, all modifications succeeded
            self.conn.commit()
            logger.info(f"Successfully modified {len(modified_tables)} table(s)")
            return True, None, None

        except Exception as e:
            self.conn.rollback()
            return (
                False,
                f"Transaction error: {str(e)}",
                {"error_type": "TransactionError", "error": str(e)},
            )

    ### Functions for approach with SQL generation

    def execute_sql_generation_queries(
        self, sql_queries: str
    ) -> tuple[bool, Optional[str], Optional[dict]]:
        """
        Execute SQL INSERT queries generated by LLM.

        Args:
            sql_queries (str): SQL INSERT statements to execute

        Returns:
            tuple: Tuple of (success: bool, error_message: Optional[str], error_details: Optional[dict])
        """
        try:
            # Ensure connection is active
            if not self.connect():
                return False, "Failed to connect to database", None

            # Begin transaction
            self.cursor.execute("BEGIN")

            # Temporarily disable foreign key checks for insertion
            self.cursor.execute("SET CONSTRAINTS ALL DEFERRED")

            # Split queries by semicolon and execute each one
            queries = [q.strip() for q in sql_queries.split(";") if q.strip()]

            for idx, query in enumerate(queries):
                try:
                    logger.info(f"Executing query {idx + 1}/{len(queries)}")
                    logger.debug(f"Query: {query}")
                    self.cursor.execute(query)

                except errors.UniqueViolation as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"Unique constraint violation in query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "UniqueViolation",
                            "error": str(e),
                        },
                    )

                except errors.ForeignKeyViolation as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"Foreign key constraint violation in query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "ForeignKeyViolation",
                            "error": str(e),
                        },
                    )

                except errors.NotNullViolation as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"NOT NULL constraint violation in query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "NotNullViolation",
                            "error": str(e),
                        },
                    )

                except errors.CheckViolation as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"Check constraint violation in query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "CheckViolation",
                            "error": str(e),
                        },
                    )

                except errors.DataError as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"Data type error in query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "DataError",
                            "error": str(e),
                        },
                    )

                except errors.SyntaxError as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"SQL syntax error in query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "SyntaxError",
                            "error": str(e),
                        },
                    )

                except Exception as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"Error executing query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "GeneralError",
                            "error": str(e),
                        },
                    )

            # If we got here, all queries succeeded
            self.conn.commit()
            logger.info(f"Successfully executed {len(queries)} queries")
            return True, None, None

        except Exception as e:
            self.conn.rollback()
            return (
                False,
                f"Transaction error: {str(e)}",
                {"error_type": "TransactionError", "error": str(e)},
            )

    def execute_sql_modification_queries(
        self,
        sql_queries: str,
    ) -> tuple[bool, Optional[str], Optional[dict], Optional[list[str]]]:
        """
        Execute SQL modification queries (UPDATE, DELETE, INSERT).

        Args:
            sql_queries (str): SQL statements to execute for modifications

        Returns:
            tuple: Tuple of (success: bool, error_message: Optional[str], error_details: Optional[dict], modified_tables: Optional[list[str]])
        """
        try:
            # Ensure connection is active
            if not self.connect():
                return False, "Failed to connect to database", None, None

            # Begin transaction
            self.cursor.execute("BEGIN")

            # Temporarily disable foreign key checks for insertion
            self.cursor.execute("SET CONSTRAINTS ALL DEFERRED")

            # Split queries by semicolon and execute each one
            queries = [q.strip() for q in sql_queries.split(";") if q.strip()]

            # Track modified tables
            modified_tables = set()

            for idx, query in enumerate(queries):
                try:
                    logger.info(
                        f"Executing modification query {idx + 1}/{len(queries)}"
                    )

                    # Extract table name from query
                    query_upper = query.upper().strip()
                    if query_upper.startswith("UPDATE"):
                        # Extract table name after UPDATE
                        table_name = query.split()[1].strip().split()[0].strip('`"')
                        modified_tables.add(table_name)
                    elif query_upper.startswith("DELETE FROM"):
                        # Extract table name after DELETE FROM
                        table_name = (
                            query.split("FROM")[1].strip().split()[0].strip('`"')
                        )
                        modified_tables.add(table_name)
                    elif query_upper.startswith("INSERT INTO"):
                        # Extract table name after INSERT INTO
                        table_name = (
                            query.split("INTO")[1].strip().split()[0].strip('`"')
                        )
                        modified_tables.add(table_name)

                    self.cursor.execute(query)

                except errors.UniqueViolation as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"Unique constraint violation in query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "UniqueViolation",
                            "error": str(e),
                        },
                        None,
                    )

                except errors.ForeignKeyViolation as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"Foreign key constraint violation in query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "ForeignKeyViolation",
                            "error": str(e),
                        },
                        None,
                    )

                except errors.NotNullViolation as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"NOT NULL constraint violation in query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "NotNullViolation",
                            "error": str(e),
                        },
                        None,
                    )

                except errors.CheckViolation as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"Check constraint violation in query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "CheckViolation",
                            "error": str(e),
                        },
                        None,
                    )

                except errors.DataError as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"Data type error in query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "DataError",
                            "error": str(e),
                        },
                        None,
                    )

                except errors.SyntaxError as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"SQL syntax error in query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "SyntaxError",
                            "error": str(e),
                        },
                        None,
                    )

                except Exception as e:
                    self.conn.rollback()
                    return (
                        False,
                        f"Error executing query {idx + 1}",
                        {
                            "query_index": idx,
                            "query": query,
                            "error_type": "GeneralError",
                            "error": str(e),
                        },
                        None,
                    )

            # If we got here, all queries succeeded
            self.conn.commit()
            logger.info(f"Successfully executed {len(queries)} modification queries")
            logger.info(f"Modified tables: {', '.join(sorted(modified_tables))}")
            return True, None, None, list(sorted(modified_tables))

        except Exception as e:
            self.conn.rollback()
            return (
                False,
                f"Transaction error: {str(e)}",
                {"error_type": "TransactionError", "error": str(e)},
                None,
            )
    
    def drop_all_tables(self) -> tuple[bool, Optional[str]]:
        """
        Drop all tables in the public schema.

        Returns:
            tuple: Tuple of (success: bool, error_message: Optional[str])
        """
        try:
            self.cursor.execute("""
                SELECT tablename FROM pg_tables 
                WHERE schemaname = 'public'
            """)
            tables = self.cursor.fetchall()

            for table in tables:
                self.cursor.execute(f'DROP TABLE IF EXISTS "{table[0]}" CASCADE')

            self.conn.commit()
            logger.info(f"Dropped all {len(tables)} table(s) from public schema.")
            return True, None
        except Exception as e:
            self.conn.rollback()
            return False, str(e)

    def drop_tables_from_schema(self, ddl_schema: str) -> tuple[bool, Optional[str]]:
        """
        Drop only tables that exist in the provided DDL schema (case-insensitive).

        Args:
            ddl_schema: DDL schema string containing CREATE TABLE statements

        Returns:
            tuple: Tuple of (success: bool, error_message: Optional[str])
        """
        try:
            # Extract table names from DDL schema (case-insensitive)
            # Matches: CREATE TABLE table_name, CREATE TABLE IF NOT EXISTS table_name
            pattern = r'CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?["`]?(\w+)["`]?'
            schema_tables = re.findall(pattern, ddl_schema, re.IGNORECASE)
            
            if not schema_tables:
                logger.info("No tables found in DDL schema.")
                return True, None
            
            # Normalize table names to lowercase for comparison
            schema_tables_lower = [table.lower() for table in schema_tables]
            
            # Get existing tables in public schema
            self.cursor.execute("""
                SELECT tablename FROM pg_tables 
                WHERE schemaname = 'public'
            """)
            existing_tables = self.cursor.fetchall()
            
            # Drop tables that exist in both DDL and database (case-insensitive match)
            dropped_count = 0
            for table in existing_tables:
                if table[0].lower() in schema_tables_lower:
                    self.cursor.execute(f'DROP TABLE IF EXISTS "{table[0]}" CASCADE')
                    dropped_count += 1
            
            self.conn.commit()
            logger.info(f"Dropped {dropped_count} table(s) from DDL schema.")
            return True, None
            
        except Exception as e:
            self.conn.rollback()
            return False, str(e)


def get_postgresql_validator() -> PostgreSQLValidator:
    """
    Helper function to create a PostgreSQLValidator instance with env vars.
    Returns:
        PostgreSQLValidator instance
    """
    return PostgreSQLValidator(
        host=host, port=port, database=database, user=user, password=password
    )
