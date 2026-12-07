"""Podešavanja iz okruženja (.env).

  AGENT_LLM      real | fake        (podrazumevano real)
  DATA_SOURCE    file | http        (podrazumevano file)
  APP_BASE_URL   adresa Next.js aplikacije (podrazumevano http://127.0.0.1:3000)
  SERVICE_KEY    zajednička tajna sa aplikacijom (AGENT_SERVICE_KEY u Next.js .env)
"""

import os

from dotenv import load_dotenv

from .data_client import FileDataClient, HttpDataClient

load_dotenv()

SERVICE_KEY = os.getenv("SERVICE_KEY", "")


def make_client():
    if os.getenv("DATA_SOURCE", "file") == "http":
        return HttpDataClient(os.getenv("APP_BASE_URL", "http://127.0.0.1:3000"), SERVICE_KEY)
    return FileDataClient()


def make_model():
    from .llm import FakeQuizModel, get_model
    return FakeQuizModel() if os.getenv("AGENT_LLM", "real") == "fake" else get_model()
