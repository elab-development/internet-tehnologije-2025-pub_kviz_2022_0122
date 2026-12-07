"""Konfiguracija jezičkog modela."""

import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.rate_limiters import InMemoryRateLimiter

load_dotenv()

DEFAULT_MODEL = "google_genai:gemini-3.5-flash-lite"

# besplatni nivo ima limit po minutu: nalet od 5 zahteva, zatim jedan na 5 s
LIMITER = InMemoryRateLimiter(
    requests_per_second=float(os.getenv("AGENT_RPS", "0.2")),
    check_every_n_seconds=0.1,
    max_bucket_size=5,
)


def get_model():
    return init_chat_model(os.getenv("AGENT_MODEL", DEFAULT_MODEL),
                           timeout=60, max_retries=2, rate_limiter=LIMITER)


class FakeQuizModel:
    """Lažni model za pokretanje bez API ključa; izveštaj sastavlja od prvih redova podataka."""

    def bind_tools(self, tools):
        return self

    def with_structured_output(self, schema):
        raise NotImplementedError("lažni model ne pravi strukturu → graf koristi rezervni put")

    def invoke(self, poruke):
        from langchain_core.messages import AIMessage
        if "analitičar Srpske" in str(poruke[0].content):
            return AIMessage("Beleške: obrasci su navedeni u metrikama.")
        podaci = str(poruke[1].content).splitlines()
        return AIMessage("# Izveštaj\n" + "\n".join(podaci[:4]))
