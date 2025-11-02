import os
from dotenv import load_dotenv
from google import genai

load_dotenv()
project_id = os.getenv("GCP_PROJECT_ID")
location = os.getenv("GCP_LOCATION")


def get_client() -> genai.Client:
    """Initialize and return the Vertex AI client."""
    return genai.Client(
        vertexai=True,
        project=project_id,
        location=location
    )