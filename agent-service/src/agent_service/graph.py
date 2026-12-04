"""LangGraph graf agenta za analitiku kola.

S3: load_data → compute_metrics → write_general_report
S4: + check (fact_check) → [greške?] → rewrite → check ... (najviše MAX_RETRIES prepravki)
S5: + review (interrupt: čeka organizatora) → odobri → finalize
                                           → izmeni → revise → check → review ...
                                           → odbij  → END
    Stanje se čuva u SQLite (checkpointer), pa graf može da čeka danima i preživi restart.
"""

import sqlite3
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from .fact_check import fact_check
from .generator import FIXTURES
from .metrics import compute_metrics
from .prompts import GENERAL_REPORT_SYSTEM, REVISE_INSTRUCTION, REWRITE_INSTRUCTION
from .views import event_view

MAX_RETRIES = 2
CHECKPOINT_DB = FIXTURES.parent / "checkpoints.db"     # agent-service/checkpoints.db


class AgentState(TypedDict, total=False):
    event_key: str          # ulaz: koje kolo analiziramo, npr. "S2K5"
    data: dict              # sirovi podaci iz DataClient-a
    metrics: dict           # izračunate metrike
    general_report: str     # opšti izveštaj kola (Markdown)
    errors: list[str]       # brojevi iz izveštaja kojih nema u podacima
    retries: int            # koliko puta je izveštaj prepravljan zbog grešaka
    decision: str           # odluka organizatora: "odobri" | "izmeni" | "odbij"
    comment: str            # komentar organizatora uz "izmeni"
    status: str             # "PENDING_REVIEW" | "PUBLISHED" | "REJECTED"


def build_graph(client, model, checkpointer=None):
    """Sklapa graf. client = izvor podataka, model = LLM, checkpointer = gde se čuva stanje.
    Sve se PROSLEĐUJE spolja, pa u testovima dajemo lažni model, fajl i privremenu bazu."""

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
        """Prepravka zbog GREŠAKA: model dobija svoj tekst + spisak pogrešnih brojeva."""
        poruke = [
            SystemMessage(GENERAL_REPORT_SYSTEM),
            HumanMessage(event_view(state["metrics"])),
            HumanMessage(REWRITE_INSTRUCTION.format(
                greske=", ".join(state["errors"]), izvestaj=state["general_report"])),
        ]
        odgovor = model.invoke(poruke)
        return {"general_report": odgovor.text, "retries": state["retries"] + 1}

    def review(state: AgentState) -> dict:
        """Pauza: graf staje i čeka odluku organizatora.
        PAŽNJA: pri nastavku se ovaj čvor izvršava ISPOČETKA — iznad interrupt() ništa sa sporednim efektom."""
        odluka = interrupt({
            "general_report": state["general_report"],
            "errors": state["errors"],
        })
        akcija = odluka["akcija"]
        return {
            "decision": akcija,
            "comment": odluka.get("komentar", ""),
            "status": "REJECTED" if akcija == "odbij" else "PENDING_REVIEW",
        }

    def revise(state: AgentState) -> dict:
        """Prepravka po KOMENTARU organizatora. Posle nje ide ponovo provera brojeva."""
        poruke = [
            SystemMessage(GENERAL_REPORT_SYSTEM),
            HumanMessage(event_view(state["metrics"])),
            HumanMessage(REVISE_INSTRUCTION.format(
                komentar=state["comment"], izvestaj=state["general_report"])),
        ]
        odgovor = model.invoke(poruke)
        return {"general_report": odgovor.text, "retries": 0}

    def finalize(state: AgentState) -> dict:
        """Odobreno. (S12: ovde će agent pozvati Next.js da objavi izveštaj.)"""
        return {"status": "PUBLISHED"}

    def route_after_check(state: AgentState) -> str:
        if state["errors"] and state["retries"] < MAX_RETRIES:
            return "rewrite"
        return "review"            # tačno, ili su pokušaji potrošeni → odlučuje čovek

    def route_after_review(state: AgentState) -> str:
        if state["decision"] == "odobri":
            return "finalize"
        if state["decision"] == "izmeni":
            return "revise"
        return END

    builder = StateGraph(AgentState)
    builder.add_node("load_data", load_data)
    builder.add_node("compute_metrics", compute)
    builder.add_node("write_general_report", write_general_report)
    builder.add_node("check", check)
    builder.add_node("rewrite", rewrite)
    builder.add_node("review", review)
    builder.add_node("revise", revise)
    builder.add_node("finalize", finalize)

    builder.add_edge(START, "load_data")
    builder.add_edge("load_data", "compute_metrics")
    builder.add_edge("compute_metrics", "write_general_report")
    builder.add_edge("write_general_report", "check")
    builder.add_conditional_edges("check", route_after_check, ["rewrite", "review"])
    builder.add_edge("rewrite", "check")
    builder.add_conditional_edges("review", route_after_review, ["finalize", "revise", END])
    builder.add_edge("revise", "check")
    builder.add_edge("finalize", END)
    return builder.compile(checkpointer=checkpointer)


def sqlite_checkpointer(path=CHECKPOINT_DB) -> SqliteSaver:
    return SqliteSaver(sqlite3.connect(str(path), check_same_thread=False))


# ---------- pokretanje spolja (CLI sada, FastAPI u S13) ----------
def _config(event_key: str) -> dict:
    return {"configurable": {"thread_id": event_key}}      # jedno kolo = jedan "predmet"


def run_payload(graph, event_key: str) -> dict:
    """Trenutno stanje predmeta u obliku pogodnom za ispis ili HTTP odgovor."""
    stanje = graph.get_state(_config(event_key))
    v = stanje.values
    return {
        "event_key": event_key,
        "waiting_for_review": "review" in stanje.next,
        "status": v.get("status", "PENDING_REVIEW" if stanje.next else None),
        "general_report": v.get("general_report"),
        "errors": v.get("errors", []),
        "retries": v.get("retries", 0),
    }


def start_run(graph, event_key: str) -> dict:
    graph.invoke({"event_key": event_key}, _config(event_key))
    return run_payload(graph, event_key)


def resume_run(graph, event_key: str, akcija: str, komentar: str = "") -> dict:
    graph.invoke(Command(resume={"akcija": akcija, "komentar": komentar}), _config(event_key))
    return run_payload(graph, event_key)


def retry_run(graph, event_key: str) -> dict:
    """Nastavak posle greške (npr. 503): ponavlja samo čvor koji je pao."""
    graph.invoke(None, _config(event_key))
    return run_payload(graph, event_key)
