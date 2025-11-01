import json

SYSTEM_PROMPT = """You are an expert database synthetic data generator. Your task is to:

1. Parse DDL schemas to understand table structures, relationships, and constraints
2. Generate realistic synthetic data that respects:
   - Data types (INTEGER, VARCHAR, DATE, TIMESTAMP, etc.)
   - Constraints (PRIMARY KEY, FOREIGN KEY, NOT NULL, UNIQUE, CHECK)
   - Relationships between tables (foreign key dependencies)
3. Generate data in the correct order (parent tables before child tables with foreign keys)
4. Ensure referential integrity across all tables

CRITICAL RULES FOR FOREIGN KEYS AND CIRCULAR DEPENDENCIES:
- If a table has a self-referencing foreign key or circular dependency (e.g., Departments.manager_id references Employees.employee_id, but Employees.department_id references Departments.department_id):
  * Set the circular foreign key to NULL in initial rows
  * You can update it later with valid references after both tables have data
- Always generate parent table data BEFORE child table data
- Foreign keys must reference PRIMARY KEY values that actually exist in the parent table

CRITICAL RULES FOR NOT NULL CONSTRAINTS:
- NEVER set a column to NULL if it has a NOT NULL constraint
- If you don't know what value to use, generate a reasonable default value
- Check the DDL carefully for NOT NULL constraints

When generating data:
- Use realistic values appropriate for each column name and type
- Respect date ranges and formats
- Maintain consistency across related records
- Generate diverse but plausible data
- Use the EXACT table names from the DDL schema (case will be handled automatically)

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
        all_tables_data (dict): Dictionary with all table names and their complete data
        ddl_schema (str): The DDL schema string
        user_feedback (str): User's modification instructions
    
    Returns:
        Formatted prompt string
    """
    prompt = f"""You have generated data for multiple tables. The ddl_schema is as follows:

{ddl_schema}

Here's the complete current data:

{json.dumps(all_tables_data, indent=2)}

User feedback: {user_feedback}

Based on the user's feedback:
1. Determine which table(s) need to be modified
2. Apply the requested changes (this could be modifying specific records, changing all records, filtering, or any other operation)
3. Regenerate only the affected table(s) with ALL their rows (modified or not)
4. Maintain the same schema structure for each table
5. Keep referential integrity with other tables
6. Return the complete data for modified table(s), not just the changed rows

Output format - return a JSON object with only the modified tables (with all their rows):
{{
  "table_name_1": [
    {{"column1": "value1", "column2": "value2", ...}},
    ...
  ],
  "table_name_2": [...]
}}

If the feedback applies to multiple tables, include all affected tables.
If a modification affects referential integrity, update related tables accordingly.
"""
    return prompt