import os
from langfuse import Langfuse
from dotenv import load_dotenv

load_dotenv()

def get_langfuse() -> Langfuse:
    """Get Langfuse client instance."""
    langfuse = Langfuse(
        public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
        secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
        host=os.getenv("LANGFUSE_HOST")
    )
    return langfuse