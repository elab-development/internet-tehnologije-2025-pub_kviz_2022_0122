"""LangGraph graf agenta za analitiku kola.

S3: load_data → compute_metrics → write_general_report
S4: + check (fact_check) → [greške?] → rewrite → check ... (najviše MAX_RETRIES prepravki)
S5: + review (interrupt: čeka organizatora) → odobri → finalize
                                           → izmeni → revise → check → review ...
                                           → odbij  → END
    Stanje se čuva u SQLite (checkpointer), pa graf može da čeka danima i preživi restart.
S6: posle compute_metrics PARALELNO: write_general_report + write_team_report × broj timova (Send)
    → collect (čeka SVE) → check. Izveštaji timova se spajaju reducerom merge_reports.
S7: compute_metrics → analyst_agent ⇄ run_tools (ReAct: model SAM bira alate, najviše MAX_TOOL_ROUNDS)
    → extract_insights (structured output) → pisanje izveštaja (S6)
"""

import sqlite3
from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage, HumanMessage, RemoveMessage, SystemMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import REMOVE_ALL_MESSAGES, add_messages
from langgraph.types import Command, RetryPolicy, Send, interrupt

from .fact_check import fact_check
from .generator import FIXTURES
from .metrics import compute_metrics
from .prompts import (ANALYST_SYSTEM, EXTRACT_SYSTEM, GENERAL_REPORT_SYSTEM, REVISE_INSTRUCTION,
                      REWRITE_INSTRUCTION, TEAM_REPORT_SYSTEM)
from .schemas import Analiza
from .tools import make_tools
from .views import event_view, team_view

MAX_RETRIES = 2
MAX_TOOL_ROUNDS = 3                                   # najviše 3 kruga poziva alata
CHECKPOINT_DB = FIXTURES.parent / "checkpoints.db"     # agent-service/checkpoints.db
LLM_RETRY = RetryPolicy(max_attempts=3)                 # 503/429 na besplatnom nivou → pokušaj ponovo


def merge_reports(staro: dict | None, novo: dict | None) -> dict:
    """Reducer za izveštaje timova: paralelne grane vraćaju {tim: tekst}, ovde se spajaju u jedan rečnik.
    Kasniji tekst za isti tim (prepravka) zamenjuje raniji."""
    return {**(staro or {}), **(novo or {})}


class AgentState(TypedDict, total=False):
    event_key: str          # ulaz: koje kolo analiziramo, npr. "S2K5"
    data: dict              # sirovi podaci iz DataClient-a
    metrics: dict           # izračunate metrike
    messages: Annotated[list[AnyMessage], add_messages]      # razgovor analitičara sa alatima (ReAct)
    insights: list[dict]    # strukturisani uvidi analitičara (šema Uvid)
    general_report: str     # opšti izveštaj kola (Markdown)
    team_reports: Annotated[dict[str, str], merge_reports]   # {"T4": "tekst za Team Priboj", ...}
    errors: dict[str, list[str]]   # {"general" ili ključ tima: [pogrešni brojevi]}; prazno = sve tačno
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
        metrics = compute_metrics(state["data"])
        return {
            "metrics": metrics,
            # nov razgovor za analitičara (RemoveMessage briše eventualni stari iz istog predmeta)
            "messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES),
                         SystemMessage(ANALYST_SYSTEM), HumanMessage(event_view(metrics))],
        }

    # ---------- S7: analitičar (ReAct) ----------
    def analyst_agent(state: AgentState) -> dict:
        """Model čita metrike i SAM odlučuje: pozovi alat ili napiši beleške."""
        alati = make_tools(client, state["data"])
        odgovor = model.bind_tools(alati).invoke(state["messages"])
        return {"messages": [odgovor]}

    def run_tools(state: AgentState) -> dict:
        """Izvršava alate koje je model tražio (isto kao for petlja iz v2/v3)."""
        alati = {t.name: t for t in make_tools(client, state["data"])}
        return {"messages": [alati[p["name"]].invoke(p) for p in state["messages"][-1].tool_calls]}

    def route_after_analyst(state: AgentState) -> str:
        krugova = sum(1 for m in state["messages"] if getattr(m, "tool_calls", None))
        if state["messages"][-1].tool_calls and krugova <= MAX_TOOL_ROUNDS:
            return "run_tools"
        return "extract_insights"

    def extract_insights(state: AgentState) -> dict:
        """Structured output: slobodne beleške analitičara → lista Uvid objekata."""
        analiza = model.with_structured_output(Analiza).invoke([
            SystemMessage(EXTRACT_SYSTEM),
            HumanMessage(event_view(state["metrics"])),
            HumanMessage("Beleške analitičara:\n" + state["messages"][-1].text),
        ])
        return {"insights": [u.model_dump() for u in analiza.uvidi]}

    def write_general_report(state: AgentState) -> dict:
        poruke = [
            SystemMessage(GENERAL_REPORT_SYSTEM),
            HumanMessage(event_view(state["metrics"], state.get("insights"))),
        ]
        odgovor = model.invoke(poruke)
        return {"general_report": odgovor.text, "retries": 0}

    def fan_out(state: AgentState) -> list[Send]:
        """Dinamička ivica: po jedan zadatak write_team_report za SVAKI tim koji je igrao."""
        return [Send("write_team_report",
                     {"team_key": t, "metrics": state["metrics"], "insights": state.get("insights", [])})
                for t in state["metrics"]["teams"]]

    def write_team_report(zadatak: dict) -> dict:
        """Jedna paralelna kopija: dobija SAMO svoj zadatak iz Send-a, ne ceo State."""
        poruke = [
            SystemMessage(TEAM_REPORT_SYSTEM),
            HumanMessage(team_view(zadatak["metrics"], zadatak["team_key"], zadatak["insights"])),
        ]
        odgovor = model.invoke(poruke)
        return {"team_reports": {zadatak["team_key"]: odgovor.text}}

    def collect(state: AgentState) -> dict:
        """Tačka spajanja: izvršava se tek kad su GOTOVI i opšti izveštaj i svi izveštaji timova."""
        return {}

    def izvori(state: AgentState) -> dict[str, tuple[str, str, str]]:
        """Za svaki tekst: (sistemska poruka, ono što je model video, sam tekst)."""
        m, uv = state["metrics"], state.get("insights")
        parovi = {"general": (GENERAL_REPORT_SYSTEM, event_view(m, uv), state["general_report"])}
        for t, tekst in state.get("team_reports", {}).items():
            parovi[t] = (TEAM_REPORT_SYSTEM, team_view(m, t, uv), tekst)
        return parovi

    def check(state: AgentState) -> dict:
        """Bez modela: svaki izveštaj se proverava naspram onoga što je NJEGOV poziv modela video."""
        greske = {}
        for kljuc, (_, izvor, tekst) in izvori(state).items():
            pogresni = fact_check(tekst, izvor)
            if pogresni:
                greske[kljuc] = pogresni
        return {"errors": greske}

    def rewrite(state: AgentState) -> dict:
        """Prepravka zbog GREŠAKA — samo tekstovi koji imaju greške."""
        sve = izvori(state)
        izmene = {"retries": state["retries"] + 1}
        for kljuc, pogresni in state["errors"].items():
            sistem, izvor, tekst = sve[kljuc]
            odgovor = model.invoke([
                SystemMessage(sistem),
                HumanMessage(izvor),
                HumanMessage(REWRITE_INSTRUCTION.format(greske=", ".join(pogresni), izvestaj=tekst)),
            ])
            if kljuc == "general":
                izmene["general_report"] = odgovor.text
            else:
                izmene.setdefault("team_reports", {})[kljuc] = odgovor.text
        return izmene

    def review(state: AgentState) -> dict:
        """Pauza: graf staje i čeka odluku organizatora.
        PAŽNJA: pri nastavku se ovaj čvor izvršava ISPOČETKA — iznad interrupt() ništa sa sporednim efektom."""
        odluka = interrupt({
            "general_report": state["general_report"],
            "team_reports": state.get("team_reports", {}),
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
            HumanMessage(event_view(state["metrics"], state.get("insights"))),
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
    builder.add_node("analyst_agent", analyst_agent, retry_policy=LLM_RETRY)
    builder.add_node("run_tools", run_tools)
    builder.add_node("extract_insights", extract_insights, retry_policy=LLM_RETRY)
    builder.add_node("write_general_report", write_general_report, retry_policy=LLM_RETRY)
    builder.add_node("write_team_report", write_team_report, retry_policy=LLM_RETRY)
    builder.add_node("collect", collect)
    builder.add_node("check", check)
    builder.add_node("rewrite", rewrite)
    builder.add_node("review", review)
    builder.add_node("revise", revise)
    builder.add_node("finalize", finalize)

    builder.add_edge(START, "load_data")
    builder.add_edge("load_data", "compute_metrics")
    builder.add_edge("compute_metrics", "analyst_agent")
    builder.add_conditional_edges("analyst_agent", route_after_analyst, ["run_tools", "extract_insights"])
    builder.add_edge("run_tools", "analyst_agent")                               # ReAct petlja
    builder.add_edge("extract_insights", "write_general_report")                # grana 1
    builder.add_conditional_edges("extract_insights", fan_out, ["write_team_report"])  # grana 2: N kopija
    builder.add_edge(["write_general_report", "write_team_report"], "collect")   # čekaj SVE grane
    builder.add_edge("collect", "check")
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
        "team_reports": v.get("team_reports", {}),
        "insights": v.get("insights", []),
        "tool_calls": [p["name"] for m in v.get("messages", []) for p in (getattr(m, "tool_calls", None) or [])],
        "errors": v.get("errors", {}),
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
