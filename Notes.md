# Guardrails

- in `src/config/safety_settings.py` I defined SAFETY_SETTINGS dictionary which contains different harm categories preventing llm from generating harmful content. There are also JAILBREAK_PATTERNS that are used to detect if user is trying to bypass the guardrails and monitored by Langfuse.

- in `src/tracing/langfuse_client.py` I set up Langfuse client that is used to monitor llm calls and conversations. It is also used to monitor if guardrails are not violated.

# Time complexity

- in `documents/time_comparison.md` - Long story short SQL generation is is the most efficient approach and needs less tokens than json generation and modification. Function calling with json struggle with library ddl as it is more complex.

# Prompts

- in `src/prompts/prompts.yaml` I gathered all the prompts used in the project in one file for easier management. In `src/prompts/prompt_loader.py` I implemented utility function to load the prompts from yaml file.

# Postprocessing llm code response

- in `src/llm_functions/response_postprocessing.py` I implemented function that can extraxt code form given language model response. It can handle both markdown formatted code blocks and plain code snippets.

# Everything comes from yaml
- just did it :)

# Tables descriptions in json

- in `src/vector_database/tables_descriptions/` I created json files containing descriptions of tables for each schema used in the project. These descriptions are used in RAG approach to provide context to llm during data generation and querying.
- Format of such a file is as follows:
```json
{
  "schema_name": "schema",
  "tables": {
      {
    "table1_name": "Name of the table",
    "columns": "column1 (data type and constraints, description), column2 (data type, description), ...",
    "description": "Description of the table in natural language.",
    "table_ddl" : "CREATE TABLE ...;"
      },
      {
    "table2_name": "Name of the table",
    "columns": "column1 (data type and constraints, description), column2 (data type, description), ...",
    "description": "Description of the table in natural language.",
    "table_ddl" : "CREATE TABLE ...;"
  }, ...
}
```

# Vector db

- `src/vector_database/vectorstore.py` 
    - `get_google_embedding()` - function to get embedding model from google genai client for given string.
    - `load_schema_files()` - function to load all schema json files from given directory.
    - `create_document_text()` - function to create text representation of table description for embedding.
    - `create_vector_database()` - function to create chromadb vector database from schema json files.

- `src/vector_database/table_retriever.py`
      - Class TableRetriever is responsible for retrieving relevant table descriptions from vector database based on user query.
          - retrieve_tables() - retrieve top N relevant tables based on similarity to user query.
          - get_combined_ddl() - combine DDL statements of retrieved tables into single string for context.
          - retrieve_alltables_from_schema() - retrieve all tables from given schema json file - non-Rag mode.

# Retrieval and augmentation

- `src/llm_functions/sql_fuction_calling_modifying_with_rag.py` - modified prompt to give only relevant tables obtained from vector db based on user query.

# Validation of DDL

- As for now in notebook I have implemented llm responsible for verifying whetere ddl meets requirements. If so it says 'No conversion needed', else it provides corrected ddl. I tested it and it works as expected.
- `learning/IMPORTANT_transforming_ddl.ipynb`

# Possibility of changing names of columns, tables etc.

- If we implement it, using RAG will not make sense as we will need to recreate the whole ddl schema, and also descriptions for each change.

# To consider 

- When we use json approach it is obvious that we need to show the whole tables to llm, but when we use sql generation only, we can use only the schema. But then it will not be able to detect e.g. existing primary keys etc.