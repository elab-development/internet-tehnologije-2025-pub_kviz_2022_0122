"""Pravljenje modela na jednom mestu: promena modela = promena jedne linije (ili AGENT_MODEL u .env)."""

import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()

DEFAULT_MODEL = "google_genai:gemini-3.5-flash-lite"


def get_model():
    return init_chat_model(os.getenv("AGENT_MODEL", DEFAULT_MODEL), timeout=60, max_retries=2)
