"""Pravljenje modela na jednom mestu: promena modela = promena jedne linije (ili AGENT_MODEL u .env)."""

import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.rate_limiters import InMemoryRateLimiter

load_dotenv()

DEFAULT_MODEL = "google_genai:gemini-3.5-flash-lite"

# Ograničavač zahteva (preuzeto iz referentnog rešenja): besplatni nivo ima limit po minutu.
# Dozvoljava nalet od 5 zahteva odjednom (paralelni izveštaji), pa najviše 1 na 5 s.
# Posledica za merenje: paralelizam ubrzava manje nego što bi mogao (vidi poglavlje 5).
LIMITER = InMemoryRateLimiter(
    requests_per_second=float(os.getenv("AGENT_RPS", "0.2")),
    check_every_n_seconds=0.1,
    max_bucket_size=5,
)


def get_model():
    return init_chat_model(os.getenv("AGENT_MODEL", DEFAULT_MODEL),
                           timeout=60, max_retries=2, rate_limiter=LIMITER)


class FakeQuizModel:
    """Lažni model za probu skripti bez trošenja kvote (uv run ... --fake).
    'Piše' izveštaj tako što prepiše prve redove podataka — brojevi su zato uvek tačni."""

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
