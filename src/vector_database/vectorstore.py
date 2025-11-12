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


def load_schema_files(path: str = config.vector_database["schemas_path"]) -> list[dict]:
    """
    Load all schema JSON files
    Args:
        path (str): Path to the directory containing schema JSON files
    Returns:
        list[dict]: List of table schemas with schema names included
    """
    all_tables = []
    json_files = [
        os.path.join(path, f) for f in os.listdir(path) if f.endswith(".json")
    ]

    for json_file in json_files:
        with open(json_file, "r") as f:
            schema = json.load(f)
            schema_name = schema["schema_name"]

            for table in schema["tables"]:
                table["schema_name"] = schema_name
                all_tables.append(table)

    return all_tables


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


def create_vector_database(
    google_client: genai.Client,
    logger: logging.Logger,
    path: str = config.vector_database["schemas_path"],
    persist_directory: str = config.vector_database.get(
        "persist_directory", "chroma_db"
    ),
    collection_name: str = config.vector_database.get("collection_name", "tables"),
) -> chromadb.api.models.Collection.Collection:
    """
    Create ChromaDB vector database from schema JSON files

    Args:
        path (str): Path to the directory containing JSON files with table schemas
        logger (logging.Logger): Logger instance for logging
        google_client (genai.Client): GenAI client for embedding generation
        persist_directory (str): Directory to persist ChromaDB data
        collection_name (str): Name of the ChromaDB collection
    Returns:
        chromadb.api.models.Collection.Collection: ChromaDB collection with embedded schemas
    """

    # Initialize ChromaDB with persistence
    client = chromadb.PersistentClient(path=persist_directory)

    # Create or get collection
    try:
        collection = client.get_collection(name=collection_name)
        logger.info("Collection already exists. Deleting and recreating...")
        client.delete_collection(name=collection_name)
    except:
        pass

    collection = client.create_collection(
        name=collection_name, metadata={"description": "Database table schemas for RAG"}
    )

    # Load all tables from JSON files
    logger.info("Loading schema files...")
    all_tables = load_schema_files(path=path)
    logger.info(f"Loaded {len(all_tables)} tables")

    # Prepare data for ChromaDB
    documents = []
    metadatas = []
    ids = []
    embeddings = []

    logger.info("\nGenerating embeddings...")
    for i, table in enumerate(all_tables):
        # Create document text (will be embedded)
        doc_text = create_document_text(table)
        documents.append(doc_text)

        # Create metadata (stored but not embedded)
        metadata = {
            "schema_name": table["schema_name"],
            "table_name": table["table_name"],
            "table_ddl": table["table_ddl"],
        }
        metadatas.append(metadata)

        # Create unique ID
        table_id = f"{table['schema_name']}_{table['table_name']}"
        ids.append(table_id)

        # Generate embedding using Google's model
        embedding = get_google_embedding(google_client, doc_text)
        embeddings.append(embedding)

        logger.info(
            f"  [{i + 1}/{len(all_tables)}] Embedded: {table['schema_name']}.{table['table_name']}"
        )

    # Add all documents to ChromaDB
    logger.info("\nAdding documents to ChromaDB...")
    collection.add(
        documents=documents, metadatas=metadatas, ids=ids, embeddings=embeddings
    )

    logger.info(f"\nSuccessfully created vector database with {len(all_tables)} tables")
    logger.info(f"Database persisted at: {persist_directory}")

    return collection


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
    logger.info(f"{'=' * 60}")

    # Generate embedding for query
    query_embedding = get_google_embedding(google_client, query)

    # Query the collection (include embeddings in results)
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

    # Create vector database
    collection = create_vector_database(google_client, logger)

    # Test query
    sample_query = "Delete employees of library with ids lower than 3"
    test_query(google_client, collection, sample_query, logger)
