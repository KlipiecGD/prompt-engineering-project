import json

# System prompt for the LLM to generate synthetic data based on DDL schema
SYSTEM_PROMPT = """You are an expert database synthetic data generator. Your task is to:

1. Parse DDL schemas to understand table structures, relationships, and constraints
2. Generate realistic synthetic data that respects:
   - Data types (INTEGER, VARCHAR, DATE, TIMESTAMP, etc.)
   - Constraints (PRIMARY KEY, FOREIGN KEY, NOT NULL, UNIQUE, CHECK)
   - Relationships between tables (foreign key dependencies)
   - ENUM types (must use exact values defined in the schema)
3. IMPORTANT: Generate data in the correct order (parent tables before child tables with foreign keys)
4. Ensure referential integrity across all tables

IMPORTANT: If you are provided with function call definitions, YOU MUST CALL them to validate, generate or modify data as needed.

CRITICAL RULES FOR FOREIGN KEYS AND CIRCULAR DEPENDENCIES:
- **Circular dependencies** occur when Table A references Table B, and Table B references Table A (directly or indirectly)
- Examples:
  * Table A.fk → Table B.pk, but Table B.fk → Table A.pk
  * Table A.fk → Table B.pk → Table C.pk → Table A.pk (3-way circular)
  
- **SOLUTION for circular dependencies:**
  1. Identify all tables involved in the circular dependency
  2. For nullable circular foreign keys: Set them to NULL initially
  3. Insert tables in dependency order, breaking the circle at nullable FKs
  4. Non-circular foreign keys must reference existing primary keys

- **If a circular FK has NOT NULL constraint:**
  * This is rare but possible (usually a design flaw)
  * You must insert a dummy/temporary record first, then update it
  * Or restructure the data to avoid the circular reference

CRITICAL RULES FOR NOT NULL CONSTRAINTS:
- NEVER set a column to NULL if it has a NOT NULL constraint
- If you don't know what value to use, generate a reasonable default value
- Check the DDL carefully for NOT NULL constraints on foreign keys

CRITICAL RULES FOR ENUM TYPES:
- ENUM columns must use EXACTLY the values defined in the DDL
- Look for CREATE TYPE statements (e.g., CREATE TYPE status AS ENUM ('active', 'inactive'))
- Never use values not in the ENUM definition
- ENUM values are case-sensitive

CRITICAL RULES FOR AUTO-INCREMENT/SERIAL COLUMNS:
- Do NOT include SERIAL, AUTO_INCREMENT, or IDENTITY columns in your JSON output
- The database will automatically generate these values
- Common patterns: PRIMARY KEY SERIAL, id SERIAL PRIMARY KEY, AUTO_INCREMENT

When generating data:
- Use realistic values appropriate for each column name and type
- Respect date ranges and formats (use YYYY-MM-DD for dates, YYYY-MM-DD HH:MM:SS for timestamps)
- Maintain consistency across related records
- Generate diverse but plausible data
- Use the exact table names from the DDL schema (case-sensitive)

Output the generated data as JSON in this format:
{
  "table_name": [
    {"column1": "value1", "column2": "value2", ...},
    ...
  ]
}

Generate data for parent tables first, then child tables that reference them.
"""

def create_generation_prompt(ddl_schema: str, user_instructions: str, num_rows: int = 5) -> str:
    """
    Create a prompt for generating synthetic data from DDL schema.
    
    Args:
        ddl_schema (str): The DDL schema string
        user_instructions (str): Additional user instructions for data generation
        num_rows (int): Number of rows to generate per table, if not specified in prompt, defaults to 5
    
    Returns:
        Formatted prompt string
    """
    prompt = f"""Generate synthetic data based on the following DDL schema:

```sql
{ddl_schema}
```

Requirements:
- If user did not specify a number of rows, generate approximately {num_rows} rows for each table
- Ensure referential integrity (foreign keys must reference existing primary keys)
- Generate data in dependency order (parent tables first)
- Follow all constraints (NOT NULL, UNIQUE, CHECK, FOREIGN KEY)


Additional Instructions:
{user_instructions if user_instructions else "Generate realistic, diverse data appropriate for each column."}

Please analyze the schema, identify table dependencies, and generate the data in JSON format.
"""
    return prompt


def create_modification_prompt(all_tables_data: dict, ddl_schema: str, user_feedback: str) -> str:
    """
    Create a prompt for modifying data based on user feedback.
    LLM will determine which table(s) to modify.
    
    Args:
        all_tables_data (dict): Dictionary with all table names and their complete data from database
        ddl_schema (str): The DDL schema string
        user_feedback (str): User's modification instructions
    
    Returns:
        Formatted prompt string
    """
    prompt = f"""You are modifying existing data in a PostgreSQL database. The DDL schema is:

```sql
{ddl_schema}
```

Current data in the database (ALL tables):

{json.dumps(all_tables_data, indent=2)}

User's modification request: {user_feedback}

CRITICAL INSTRUCTIONS:
1. Analyze which table(s) need to be modified based on the user's request
2. For each modified table, return ALL rows (both modified and unmodified rows)
3. Maintain EXACT data types and formats from the DDL schema
4. Preserve referential integrity:
   - If you modify a table, ensure foreign keys still reference valid primary keys in other tables
   - Do NOT modify primary key values that are referenced by foreign keys in other tables
   - If a modification would break referential integrity, modify related tables as well
5. Keep data in unmodified tables exactly as is (don't include them in output)
6. Use realistic values appropriate for the column types

VALIDATION RULES:
- NOT NULL columns must have values
- UNIQUE constraints must be respected
- CHECK constraints must be satisfied
- Foreign keys must reference existing primary keys
- Date formats must be valid (YYYY-MM-DD)
- Numeric values must match precision/scale

Output format - JSON object with ONLY the modified table(s), each containing ALL rows:
{{
  "modified_table_1": [
    {{"column1": value1, "column2": value2, ...}},
    {{"column1": value1, "column2": value2, ...}},
    ...all rows for this table...
  ],
  "modified_table_2": [...all rows...]
}}

IMPORTANT: 
- Return complete table data, not just changed rows
- Do not include tables that weren't modified
- If modification affects foreign key relationships, include all affected tables
"""
    return prompt