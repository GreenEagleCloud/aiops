"""Gemini model for all agents: location and retries in one place."""

from google.adk.models import Gemini
from google.genai import types

from app import config


def gemini(model: str | None = None) -> Gemini:
    """Gemini served from ``config.LLM_LOCATION`` with client-side retries.

    - Location: the "eu" multi-region endpoint by default. A single region
      (europe-west3) runs out of capacity under load (429 RESOURCE_EXHAUSTED,
      first calls up to minutes); "eu" spreads the requests over several EU
      regions. RAG Engine, Sessions and Memory Bank stay in GOOGLE_CLOUD_LOCATION.
    - Retries: a 429 or 5xx is retried with exponential backoff (2, 4, 8, 16 s),
      so a single overloaded call does not abort a whole run (a concept team
      run makes 20+ model calls).
    """
    return Gemini(
        model=model or config.DEFAULT_LLM_MODEL,
        client_kwargs={"location": config.LLM_LOCATION},
        retry_options=types.HttpRetryOptions(initial_delay=2, attempts=5),
    )
