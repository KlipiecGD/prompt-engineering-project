import chromadb
from google import genai
from typing import Optional
import os

# parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
# os.sys.path.insert(0, parent_dir)

from src.logging.logger import logger
from src.config.config import config
from src.vector_database.vectorstore import get_google_embedding

class TableRetriever:
    """Retrieves relevant database tables using RAG with ChromaDB"""
    
    def __init__(
        self,
        google_client: genai.Client,
        chroma_db_path: str = config.vector_database['persist_directory'],
        collection_name: str = config.vector_database['collection_name']
    ) -> None:
        """
        Initialize the table retriever.
        
        Args:
            google_client (genai.Client): Google GenAI client for embeddings
            chroma_db_path (str): Path to ChromaDB persistent storage
            collection_name (str): Name of the ChromaDB collection
        """
        self.google_client = google_client
        self.chroma_db_path = chroma_db_path
        self.collection_name = collection_name
        
        # Initialize ChromaDB client
        try:
            self.client = chromadb.PersistentClient(path=chroma_db_path)
            self.collection = self.client.get_collection(name=collection_name)
            logger.info(f"Connected to ChromaDB collection: {collection_name}")
        except Exception as e:
            logger.error(f"Failed to connect to ChromaDB: {e}")
            raise

    def retrieve_tables(self, query: str, n_results: int = config.rag['top_n'], schema_filter: Optional[str] = None) -> dict[str, any]:
        """
        Retrieve relevant table DDLs based on user query.
        
        Args:
            query (str): User's natural language query
            n_results (int): Number of tables to retrieve
            schema_filter (Optional[str]): Optional schema name to filter results
            
        Returns:
            Dictionary containing:
            - ddl_schemas: List of DDL statements
            - table_info: List of dicts with table metadata
            - distances: Similarity distances
            - table_names_normalized: List of lowercase table names
        """
        logger.info(f"Retrieving relevant tables for query: '{query}'")
        
        # Generate embedding for the query
        query_embedding = get_google_embedding(
            client=self.google_client,
            text=query
        )

        # Build where clause for filtering if schema_filter provided
        where_clause = None
        if schema_filter:
            where_clause = {"schema_name": schema_filter}
        
        # Query ChromaDB
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where_clause,
            include=["documents", "metadatas", "distances"]
        )
        
        if not results['metadatas'] or not results['metadatas'][0]:
            logger.warning("No relevant tables found")
            return {
                "ddl_schemas": [],
                "table_info": [],
                "distances": [],
                "table_names_normalized": []
            }
        
        # Extract DDL statements and metadata
        ddl_schemas = []
        table_info = []
        table_names_normalized = []
        
        for metadata, distance in zip(results['metadatas'][0], results['distances'][0]):
            ddl_schemas.append(metadata['table_ddl'])
            table_info.append({
                'schema_name': metadata['schema_name'],
                'table_name': metadata['table_name'],
                'distance': distance
            })
            table_names_normalized.append(metadata['table_name'].lower())
        
        logger.info(f"Retrieved {len(ddl_schemas)} relevant tables:")
        for info in table_info:
            logger.info(f"  - {info['schema_name']}.{info['table_name']} (distance: {info['distance']:.4f})")
        
        return {
            "ddl_schemas": ddl_schemas,
            "table_info": table_info,
            "distances": results['distances'][0],
            "table_names_normalized": table_names_normalized
        }
    
    def get_combined_ddl(
        self,
        user_query: str,
        n_results: int = config.rag['top_n'],
        schema_filter: Optional[str] = None
    ) -> str:
        """
        Get combined DDL string of relevant tables.
        
        Args:
            user_query (str): User's natural language query
            n_results (int): Number of tables to retrieve
            schema_filter: Optional schema name to filter results
            
        Returns:
            Combined DDL string with all relevant table definitions
        """
        result = self.retrieve_tables(user_query, n_results, schema_filter)
        
        if not result['ddl_schemas']:
            return ""
        
        # Combine DDL statements with comments
        combined_ddl = []
        for ddl, info in zip(result['ddl_schemas'], result['table_info']):
            combined_ddl.append(f"-- Table: {info['schema_name']}.{info['table_name']}")
            combined_ddl.append(ddl)
            combined_ddl.append("")  
        
        return "\n".join(combined_ddl)

    def retrieve_all_tables_from_schema(self, schema_name: Optional[str] = None) -> str:
        """
        Retrieve all tables from a specific schema or from all schemas (non-RAG mode).
        Useful when you want the complete schema without filtering.
        
        Args:
            schema_name (str): Name of the schema, if None retrieves from all schemas
            
        Returns:
            str: Combined DDL string of all tables in the schema
        """
        try:
            # Build where clause based on schema_name
            where_clause = {"schema_name": schema_name} if schema_name else None
            
            # Get all documents matching the criteria
            results = self.collection.get(
                where=where_clause,
                include=["metadatas"]
            )
            
            if not results['metadatas']:
                if schema_name:
                    logger.warning(f"No tables found for schema: {schema_name}")
                else:
                    logger.warning("No tables found in the collection")
                return ""
            
            # Combine all DDLs
            combined_ddl = []
            for metadata in results['metadatas']:
                combined_ddl.append(f"-- Table: {metadata['schema_name']}.{metadata['table_name']}")
                combined_ddl.append(metadata['table_ddl'])
                combined_ddl.append("")
            
            if schema_name:
                logger.info(f"Retrieved {len(results['metadatas'])} tables from schema: {schema_name}")
            else:
                logger.info(f"Retrieved {len(results['metadatas'])} tables from all schemas")
            
            return "\n".join(combined_ddl)
            
        except Exception as e:
            error_msg = f"schema {schema_name}" if schema_name else "all schemas"
            logger.error(f"Failed to retrieve tables from {error_msg}: {e}")
            return ""
