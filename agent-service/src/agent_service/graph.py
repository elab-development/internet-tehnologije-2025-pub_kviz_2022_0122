"""LangGraph graf agenta za analitiku kola.

S3: load_data → compute_metrics → write_general_report
S4: + check (fact_check) → [greške?] → rewrite → check ... (najviše MAX_RETRIES prepravki)
Pokretanje:  uv run python -m agent_service.graph S2K5
"""

from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from .fact_check import fact_check
from .metrics import compute_metrics
from .prompts import GENERAL_REPORT_SYSTEM, REWRITE_INSTRUCTION
from .views import event_view

MAX_RETRIES = 2


class AgentState(TypedDict, total=False):
    event_key: str          # ulaz: koje kolo analiziramo, npr. "S2K5"
    data: dict              # sirovi podaci iz DataClient-a
    metrics: dict           # izračunate metrike
    general_report: str     # opšti izveštaj kola (Markdown)
    errors: list[str]       # brojevi iz izveštaja kojih nema u podacima
    retries: int            # koliko puta je izveštaj prepravljan


def build_graph(client, model):
    """Sklapa graf. client = izvor podataka, model = LLM. Oba se PROSLEĐUJU spolja,
    pa u testovima možemo da damo lažni model i fajl umesto API-ja."""

    def load_data(state: AgentState) -> dict:
        return {"data": client.get_event_data(state["event_key"])}

    def compute(state: AgentState) -> dict:
        return {"metrics": compute_metrics(state["data"])}

    def write_general_report(state: AgentState) -> dict:
        poruke = [
            SystemMessage(GENERAL_REPORT_SYSTEM),
            HumanMessage(event_view(state["metrics"])),
        ]
        odgovor = model.invoke(poruke)
        return {"general_report": odgovor.text, "retries": 0}

    def check(state: AgentState) -> dict:
        """Bez modela: proveri brojeve iz izveštaja naspram onoga što je model video."""
        greske = fact_check(state["general_report"], event_view(state["metrics"]))
        return {"errors": greske}

    def rewrite(state: AgentState) -> dict:
        """Model dobija iste podatke + svoj prethodni tekst + spisak pogrešnih brojeva."""
        poruke = [
            SystemMessage(GENERAL_REPORT_SYSTEM),
            HumanMessage(event_view(state["metrics"])),
            HumanMessage(REWRITE_INSTRUCTION.format(
                greske=", ".join(state["errors"]), izvestaj=state["general_report"])),
        ]
        odgovor = model.invoke(poruke)
        return {"general_report": odgovor.text, "retries": state["retries"] + 1}

    def route_after_check(state: AgentState) -> str:
        """Uslovna ivica: ima grešaka i ima još pokušaja → prepravi; inače kraj."""
        if state["errors"] and state["retries"] < MAX_RETRIES:
            return "rewrite"
        return END

    builder = StateGraph(AgentState)
    builder.add_node("load_data", load_data)
    builder.add_node("compute_metrics", compute)
    builder.add_node("write_general_report", write_general_report)
    builder.add_node("check", check)
    builder.add_node("rewrite", rewrite)

    builder.add_edge(START, "load_data")
    builder.add_edge("load_data", "compute_metrics")
    builder.add_edge("compute_metrics", "write_general_report")
    builder.add_edge("write_general_report", "check")
    builder.add_conditional_edges("check", route_after_check, ["rewrite", END])
    builder.add_edge("rewrite", "check")
    return builder.compile()


if __name__ == "__main__":
    import sys

    from .data_client import FileDataClient
    from .llm import get_model

    kljuc = sys.argv[1] if len(sys.argv) > 1 else "S2K5"
    graf = build_graph(FileDataClient(), get_model())
    rezultat = graf.invoke({"event_key": kljuc})
    print(rezultat["general_report"])
    print(f"\n--- provera: prepravki {rezultat['retries']}, preostale greške: {rezultat['errors'] or 'nema'}")
