import chromadb
from google import genai
from google.genai import types
import json
import os
import logging

parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
os.sys.path.insert(0, parent_dir)

from src.config.config import config
from src.client.client_setup import get_client
from src.logging.logger import logger


def get_google_embedding(client: genai.Client, text: str) -> list[float]:
    """
    Get embeddings from Google Gemini model for retrieval documents.
    Args:
        client (genai.Client): GenAI client
        text (str): Text to embed
    Returns:
        list[float]: List of embeddings
    """
    result = client.models.embed_content(
        model=config.vector_database["embedding_model"],
        contents=text,
        config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT"),
    )
    return result.embeddings[0].values


def load_schema_file(json_file_path: str) -> dict:
    """
    Load a single schema JSON file
    Args:
        json_file_path (str): Path to the JSON file
    Returns:
        dict: Schema data with tables
    """
    with open(json_file_path, "r") as f:
        schema = json.load(f)
    return schema


def get_all_schema_files(
    path: str = config.vector_database.get(
        "schemas_path", "src/vector_database/tables_descriptions/"
    ),
) -> list[str]:
    """
    Get all schema JSON file paths
    Args:
        path (str): Path to the directory containing schema JSON files
    Returns:
        list[str]: List of JSON file paths
    """
    return [os.path.join(path, f) for f in os.listdir(path) if f.endswith(".json")]


def create_document_text(table: dict) -> str:
    """
    Create searchable text from table information
    Args:
        table (dict): Table information
    Returns:
        str: Formatted string containing table details
    """
    return f"""Table: {table["table_name"]}
Columns: {table["columns"]}
Description: {table["description"]}"""


def create_collection_for_schema(
    google_client: genai.Client,
    logger: logging.Logger,
    chroma_client: chromadb.PersistentClient,
    schema_data: dict,
    collection_name: str,
) -> chromadb.api.models.Collection.Collection:
    """
    Create a ChromaDB collection for a single schema.

    Args:
        google_client (genai.Client): GenAI client for embedding generation
        logger (logging.Logger): Logger instance for logging
        chroma_client (chromadb.PersistentClient): ChromaDB persistent client
        schema_data (dict): Schema data containing tables
        collection_name (str): Name of the ChromaDB collection

    Returns:
        chromadb.api.models.Collection.Collection: ChromaDB collection with embedded schemas
    """
    schema_name = schema_data["schema_name"]

    # Delete existing collection if it exists
    try:
        chroma_client.get_collection(name=collection_name)
        logger.info(
            f"Collection '{collection_name}' already exists. Deleting and recreating..."
        )
        chroma_client.delete_collection(name=collection_name)
    except:
        pass

    # Create new collection
    collection = chroma_client.create_collection(
        name=collection_name,
        metadata={
            "description": f"Database table schemas for {schema_name}",
            "schema_name": schema_name,
        },
    )

    tables = schema_data["tables"]
    logger.info(f"Processing {len(tables)} tables for schema '{schema_name}'")

    # Prepare data for ChromaDB
    documents = []
    metadatas = []
    ids = []
    embeddings = []

    for i, table in enumerate(tables):
        # Add schema_name to table if not present
        if "schema_name" not in table:
            table["schema_name"] = schema_name

        # Create document text
        doc_text = create_document_text(table)
        documents.append(doc_text)

        # Create metadata
        metadata = {
            "schema_name": table["schema_name"],
            "table_name": table["table_name"],
            "table_ddl": table["table_ddl"],
        }
        metadatas.append(metadata)

        # Create unique ID
        table_id = f"{table['schema_name']}_{table['table_name']}"
        ids.append(table_id)

        # Generate embedding
        embedding = get_google_embedding(google_client, doc_text)
        embeddings.append(embedding)

        logger.info(
            f"  [{i + 1}/{len(tables)}] Embedded: {table['schema_name']}.{table['table_name']}"
        )

    # Add all documents to ChromaDB
    collection.add(
        documents=documents, metadatas=metadatas, ids=ids, embeddings=embeddings
    )

    logger.info(
        f"Successfully created collection '{collection_name}' with {len(tables)} tables"
    )
    return collection


def create_all_vector_databases(
    google_client: genai.Client,
    logger: logging.Logger,
    schemas_path: str = config.vector_database.get(
        "schemas_path", "src/vector_database/tables_descriptions/"
    ),
    persist_directory: str = config.vector_database.get(
        "persist_directory", "chroma_db"
    ),
) -> dict[str, str]:
    """
    Create ChromaDB vector databases for all schema JSON files.
    Each schema gets its own collection.

    Args:
        google_client (genai.Client): GenAI client for embedding generation
        logger (logging.Logger): Logger instance for logging
        schemas_path (str): Path to the directory containing JSON files with table schemas
        persist_directory (str): Directory to persist ChromaDB data

    Returns:
        dict[str, str]: Mapping of schema_name to collection_name
    """
    # Initialize ChromaDB with persistence
    chroma_client = chromadb.PersistentClient(path=persist_directory)

    # Get all schema files
    schema_files = get_all_schema_files(schemas_path)
    logger.info(f"Found {len(schema_files)} schema files")

    schema_to_collection = {}

    for schema_file in schema_files:
        logger.info(f"\n{'=' * 60}")
        logger.info(f"Processing schema file: {os.path.basename(schema_file)}")
        logger.info(f"{'=' * 60}")

        # Load schema data
        schema_data = load_schema_file(schema_file)
        schema_name = schema_data["schema_name"]

        # Create collection name (e.g., "tables_companies", "tables_library")
        collection_name = f"tables_{schema_name}"

        # Create collection for this schema
        create_collection_for_schema(
            google_client=google_client,
            logger=logger,
            chroma_client=chroma_client,
            schema_data=schema_data,
            collection_name=collection_name,
        )

        # Store mapping
        schema_to_collection[schema_name] = collection_name

    logger.info(f"\n{'=' * 60}")
    logger.info(f"Successfully created {len(schema_to_collection)} vector databases")
    logger.info(f"Database persisted at: {persist_directory}")
    logger.info(f"Schema to Collection Mapping:")
    for schema, collection in schema_to_collection.items():
        logger.info(f"{schema} -> {collection}")
    logger.info(f"{'=' * 60}")

    return schema_to_collection


def detect_schema_from_ddl(ddl_schema: str) -> str:
    """
    Detect which schema the DDL belongs to by parsing table names or schema references.

    Args:
        ddl_schema (str): The DDL schema string

    Returns:
        str: Detected schema name (e.g., 'companies', 'library', 'restaurants')
    """
    ddl_lower = ddl_schema.lower()

    # Define keywords/patterns for each schema
    schema_patterns = {
        "companies": [
            "companies",
            "departments",
            "employees",
            "projects",
            "employee_projects",
        ],
        "library": [
            "authors",
            "publishers",
            "books",
            "library_branches",
            "library_members",
            "book_inventory",
        ],
        "restaurants": [
            "restaurants",
            "customers",
            "orders",
            "menu",
            "delivery_drivers",
        ],
    }

    # Count matches for each schema
    schema_scores = {}
    for schema_name, keywords in schema_patterns.items():
        score = sum(1 for keyword in keywords if keyword in ddl_lower)
        schema_scores[schema_name] = score

    # Return schema with highest score
    detected_schema = max(schema_scores.items(), key=lambda x: x[1])

    if detected_schema[1] > 0:
        return detected_schema[0]

    # Default to first available schema if no match
    logger.warning("Could not detect schema from DDL. Defaulting to 'companies'")
    return "companies"


def test_query(
    google_client: genai.Client,
    collection: chromadb.api.models.Collection.Collection,
    query: str,
    logger: logging.Logger,
    n_results: int = config.rag.get("top_n", 5),
) -> None:
    """
    Test the vector database with a sample query
    Args:
        google_client (genai.Client): GenAI client for embedding generation
        collection (chromadb.api.models.Collection.Collection): ChromaDB collection
        query (str): Query string
        logger (logging.Logger): Logger instance for logging
        n_results (int): Number of top results to retrieve
    """
    logger.info(f"\n{'=' * 60}")
    logger.info(f"TEST QUERY: {query}")
    logger.info(f"Collection: {collection.name}")
    logger.info(f"{'=' * 60}")

    # Generate embedding for query
    query_embedding = get_google_embedding(google_client, query)

    # Query the collection
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=n_results,
        include=["documents", "metadatas", "distances", "embeddings"],
    )

    logger.info(f"\nTop {n_results} relevant tables:\n")

    for i, (doc, metadata) in enumerate(
        zip(results["documents"][0], results["metadatas"][0])
    ):
        logger.info(f"{i + 1}. {metadata['schema_name']}.{metadata['table_name']}")
        logger.info(f"   Distance: {results['distances'][0][i]:.4f}")
        logger.info(f"\n   DDL:\n{metadata['table_ddl']}\n")
        logger.info(f"   Info:\n{doc}\n")
        logger.info(
            f"   Embedding (first 5 dims): {results['embeddings'][0][i][:5]}...\n"
        )


if __name__ == "__main__":
    # Setup Google GenAI client
    google_client = get_client()

    # Create all vector databases (one collection per schema)
    schema_mapping = create_all_vector_databases(google_client, logger)

    # Uncomment below to test the vector databases
    # Test with each schema 
    # chroma_client = chromadb.PersistentClient(
    #     path=config.vector_database["persist_directory"]
    # )

    # # Test library schema
    # logger.info("\n" + "=" * 60)
    # logger.info("TESTING LIBRARY SCHEMA")
    # logger.info("=" * 60)
    # library_collection = chroma_client.get_collection(name="tables_library")
    # sample_query = "Show me employees with ids lower than 3"
    # test_query(google_client, library_collection, sample_query, logger)

    # # Test companies schema
    # logger.info("\n" + "=" * 60)
    # logger.info("TESTING COMPANIES SCHEMA")
    # logger.info("=" * 60)
    # companies_collection = chroma_client.get_collection(name="tables_companies")
    # sample_query = "Show me all projects with their budgets"
    # test_query(google_client, companies_collection, sample_query, logger)
