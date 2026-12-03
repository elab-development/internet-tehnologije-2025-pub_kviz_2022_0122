"""LangGraph graf agenta za analitiku kola.

S3: load_data → compute_metrics → write_general_report
Pokretanje:  uv run python -m agent_service.graph S2K5
"""

from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from .metrics import compute_metrics
from .prompts import GENERAL_REPORT_SYSTEM
from .views import event_view


class AgentState(TypedDict, total=False):
    event_key: str          # ulaz: koje kolo analiziramo, npr. "S2K5"
    data: dict              # sirovi podaci iz DataClient-a
    metrics: dict           # izračunate metrike
    general_report: str     # opšti izveštaj kola (Markdown)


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
        return {"general_report": odgovor.text}

    builder = StateGraph(AgentState)
    builder.add_node("load_data", load_data)
    builder.add_node("compute_metrics", compute)
    builder.add_node("write_general_report", write_general_report)

    builder.add_edge(START, "load_data")
    builder.add_edge("load_data", "compute_metrics")
    builder.add_edge("compute_metrics", "write_general_report")
    builder.add_edge("write_general_report", END)
    return builder.compile()


if __name__ == "__main__":
    import sys

    from .data_client import FileDataClient
    from .llm import get_model

    kljuc = sys.argv[1] if len(sys.argv) > 1 else "S2K5"
    graf = build_graph(FileDataClient(), get_model())
    rezultat = graf.invoke({"event_key": kljuc})
    print(rezultat["general_report"])
