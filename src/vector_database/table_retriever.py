import chromadb
from google import genai
from typing import Optional

from src.logging.logger import logger
from src.config.config import config
from src.vector_database.vectorstore import get_google_embedding, detect_schema_from_ddl


class TableRetriever:
    """Retrieves relevant database tables using RAG with ChromaDB"""

    def __init__(
        self,
        google_client: genai.Client,
        chroma_db_path: str = config.vector_database.get(
            "persist_directory", "chroma_db"
        ),
    ) -> None:
        """
        Initialize the table retriever.

        Args:
            google_client (genai.Client): Google GenAI client for embeddings
            chroma_db_path (str): Path to ChromaDB persistent storage
        """
        self.google_client = google_client
        self.chroma_db_path = chroma_db_path

        # Initialize ChromaDB client
        try:
            self.client = chromadb.PersistentClient(path=chroma_db_path)
            logger.info(f"Connected to ChromaDB at: {chroma_db_path}")
        except Exception as e:
            logger.error(f"Failed to connect to ChromaDB: {e}")
            raise

    def get_collection_for_schema(
        self, ddl_schema: str
    ) -> Optional[chromadb.api.models.Collection.Collection]:
        """
        Get the appropriate ChromaDB collection based on the DDL schema.

        Args:
            ddl_schema (str): The DDL schema string

        Returns:
            ChromaDB collection or None if not found
        """
        # Detect which schema this DDL belongs to
        schema_name = detect_schema_from_ddl(ddl_schema)
        collection_name = f"tables_{schema_name}"

        try:
            collection = self.client.get_collection(name=collection_name)
            logger.info(
                f"Using collection: {collection_name} for schema: {schema_name}"
            )
            return collection
        except Exception as e:
            logger.error(f"Failed to get collection '{collection_name}': {e}")

            # Try to list available collections
            try:
                available_collections = self.client.list_collections()
                logger.info(
                    f"Available collections: {[c.name for c in available_collections]}"
                )
            except Exception as list_error:
                logger.error(f"Could not list collections: {list_error}")

            return None

    def retrieve_tables(
        self, query: str, ddl_schema: str, n_results: int = config.rag.get("top_n", 5)
    ) -> dict[str, any]:
        """
        Retrieve relevant table DDLs based on user query.

        Args:
            query (str): User's natural language query
            ddl_schema (str): The DDL schema to determine which collection to use
            n_results (int): Number of tables to retrieve

        Returns:
            Dictionary containing:
            - ddl_schemas: List of DDL statements
            - table_info: List of dicts with table metadata
            - distances: Similarity distances
            - table_names_normalized: List of lowercase table names
            - schema_name: The detected schema name
        """
        logger.info(f"Retrieving relevant tables for query: '{query}'")

        # Get the appropriate collection based on the DDL schema
        collection = self.get_collection_for_schema(ddl_schema)

        if collection is None:
            logger.error("No collection available for retrieval")
            return {
                "ddl_schemas": [],
                "table_info": [],
                "distances": [],
                "table_names_normalized": [],
                "schema_name": None,
            }

        # Generate embedding for the query
        query_embedding = get_google_embedding(client=self.google_client, text=query)

        # Query ChromaDB
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )

        if not results["metadatas"] or not results["metadatas"][0]:
            logger.warning("No relevant tables found")
            return {
                "ddl_schemas": [],
                "table_info": [],
                "distances": [],
                "table_names_normalized": [],
                "schema_name": collection.metadata.get("schema_name"),
            }

        # Extract DDL statements and metadata
        ddl_schemas = []
        table_info = []
        table_names_normalized = []

        for metadata, distance in zip(results["metadatas"][0], results["distances"][0]):
            ddl_schemas.append(metadata["table_ddl"])
            table_info.append(
                {
                    "schema_name": metadata["schema_name"],
                    "table_name": metadata["table_name"],
                    "distance": distance,
                }
            )
            table_names_normalized.append(metadata["table_name"].lower())

        logger.info(
            f"Retrieved {len(ddl_schemas)} relevant tables from collection '{collection.name}':"
        )
        for info in table_info:
            logger.info(
                f"  - {info['schema_name']}.{info['table_name']} (distance: {info['distance']:.4f})"
            )

        return {
            "ddl_schemas": ddl_schemas,
            "table_info": table_info,
            "distances": results["distances"][0],
            "table_names_normalized": table_names_normalized,
            "schema_name": collection.metadata.get("schema_name"),
        }

    def get_combined_ddl(
        self,
        user_query: str,
        ddl_schema: str,
        n_results: int = config.rag.get("top_n", 5),
    ) -> str:
        """
        Get combined DDL string of relevant tables.

        Args:
            user_query (str): User's natural language query
            ddl_schema (str): The DDL schema to determine which collection to use
            n_results (int): Number of tables to retrieve

        Returns:
            Combined DDL string with all relevant table definitions
        """
        result = self.retrieve_tables(user_query, ddl_schema, n_results)

        if not result["ddl_schemas"]:
            return ""

        # Combine DDL statements with comments
        combined_ddl = []
        for ddl, info in zip(result["ddl_schemas"], result["table_info"]):
            combined_ddl.append(f"-- Table: {info['schema_name']}.{info['table_name']}")
            combined_ddl.append(ddl)
            combined_ddl.append("")

        return "\n".join(combined_ddl)
