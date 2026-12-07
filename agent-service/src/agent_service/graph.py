"""LangGraph graf agenta za analitiku kola.

load_data → compute_metrics → analyst_agent ⇄ run_tools → extract_insights
→ write_general_report + write_team_report × N → collect → check ⇄ rewrite
→ review (interrupt) → finalize | revise | END
"""

import operator
import sqlite3
import time
from functools import wraps
from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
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
from .views import FLAG_OPIS, event_view, team_view

MAX_RETRIES = 2
MAX_TOOL_ROUNDS = 3
CHECKPOINT_DB = FIXTURES.parent / "checkpoints.db"
LLM_RETRY = RetryPolicy(max_attempts=3)


def merge_reports(staro: dict | None, novo: dict | None) -> dict:
    """Spaja izveštaje timova koje vraćaju paralelne grane."""
    return {**(staro or {}), **(novo or {})}


class AgentState(TypedDict, total=False):
    event_key: str
    data: dict
    metrics: dict
    messages: Annotated[list[AnyMessage], add_messages]
    insights: list[dict]
    insights_source: str  # "llm" ili "fallback"
    general_report: str
    team_reports: Annotated[dict[str, str], merge_reports]
    errors: dict[str, list[str]]
    issue_log: Annotated[list[int], operator.add]
    retries: int
    decision: str  # "odobri" | "izmeni" | "odbij"
    comment: str
    status: str  # "PENDING_REVIEW" | "PUBLISHED" | "REJECTED"
    published: dict
    timings: Annotated[list[dict], operator.add]


def timed(ime: str):
    """Beleži trajanje čvora u polje timings."""
    def omotac(fn):
        @wraps(fn)
        def cvor(*args, **kwargs):
            pocetak = time.perf_counter()
            izmena = fn(*args, **kwargs) or {}
            izmena["timings"] = [{"node": ime, "seconds": round(time.perf_counter() - pocetak, 3)}]
            return izmena
        return cvor
    return omotac


def insights_from_flags(metrics: dict) -> list[dict]:
    """Rezervni uvidi iz oznaka metrika, kada model ne vrati ispravnu strukturu."""
    uvidi = []
    for t in metrics["teams"].values():
        for f in t["flags"]:
            uvidi.append({"tim": t["name"], "tip": f, "vaznost": 3, "opis": f"{t['name']}: {FLAG_OPIS[f]}."})
    return uvidi[:6]


def report_sources(metrics: dict, insights: list[dict] | None, general_report: str,
                   team_reports: dict[str, str]) -> dict[str, tuple[str, str, str]]:
    """Za svaki izveštaj vraća (sistemska poruka, ulaz modela, tekst)."""
    parovi = {"general": (GENERAL_REPORT_SYSTEM, event_view(metrics, insights), general_report)}
    for t, tekst in team_reports.items():
        parovi[t] = (TEAM_REPORT_SYSTEM, team_view(metrics, t, insights), tekst)
    return parovi


def find_problems(metrics: dict, insights: list[dict] | None, general_report: str,
                  team_reports: dict[str, str], tool_results: list[str]) -> dict[str, list[str]]:
    """Proverava da li su brojevi iz izveštaja prisutni u ulazu modela i da li je pomenut pobednik."""
    pobednik = metrics["event"]["winner"]
    greske = {}
    for kljuc, (_, izvor, tekst) in report_sources(metrics, insights, general_report, team_reports).items():
        problemi = [f"broj {b} ne postoji u podacima" for b in fact_check(tekst, izvor, *tool_results)]
        if kljuc == "general" and pobednik.lower() not in tekst.lower():
            problemi.append(f"nije pomenut pobednik kola ({pobednik})")
        if problemi:
            greske[kljuc] = problemi
    return greske


def tool_results(state: dict) -> list[str]:
    return [m.content for m in state.get("messages", []) if m.type == "tool"]


def build_graph(client, model, checkpointer=None, *,
                with_fact_check: bool = True, parallel: bool = True, with_review: bool = True):
    """Sklapa graf. Izvor podataka, model i checkpointer se prosleđuju spolja."""

    posle_nacrta = "review" if with_review else "finalize"

    @timed("load_data")
    def load_data(state: AgentState) -> dict:
        return {"data": client.get_event_data(state["event_key"])}

    @timed("compute_metrics")
    def compute(state: AgentState) -> dict:
        metrics = compute_metrics(state["data"])
        return {
            "metrics": metrics,
            # pri ponovnom pokretanju istog thread-a briše se prethodni razgovor
            "messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES),
                         SystemMessage(ANALYST_SYSTEM), HumanMessage(event_view(metrics))],
        }

    @timed("analyst_agent")
    def analyst_agent(state: AgentState) -> dict:
        alati = make_tools(client, state["data"])
        odgovor = model.bind_tools(alati).invoke(state["messages"])
        return {"messages": [odgovor]}

    @timed("run_tools")
    def run_tools(state: AgentState) -> dict:
        alati = {t.name: t for t in make_tools(client, state["data"])}
        rezultati = []
        for p in state["messages"][-1].tool_calls:
            if p["name"] in alati:
                rezultati.append(alati[p["name"]].invoke(p))
            else:
                # nepostojeći alat: modelu se vraća greška umesto da graf padne
                rezultati.append(ToolMessage(
                    content=f"Greška: alat '{p['name']}' ne postoji. Dostupni alati: {sorted(alati)}.",
                    tool_call_id=p["id"], status="error"))
        return {"messages": rezultati}

    def route_after_analyst(state: AgentState) -> str:
        krugova = sum(1 for m in state["messages"] if getattr(m, "tool_calls", None))
        if state["messages"][-1].tool_calls and krugova <= MAX_TOOL_ROUNDS:
            return "run_tools"
        return "extract_insights"

    @timed("extract_insights")
    def extract_insights(state: AgentState) -> dict:
        imena = {t["name"] for t in state["metrics"]["teams"].values()}
        try:
            analiza = model.with_structured_output(Analiza).invoke([
                SystemMessage(EXTRACT_SYSTEM),
                HumanMessage(event_view(state["metrics"])),
                HumanMessage("Beleške analitičara:\n" + state["messages"][-1].text),
            ])
            uvidi = [u.model_dump() for u in analiza.uvidi if u.tim in imena][:6]
        except Exception:
            uvidi = []
        if uvidi:
            return {"insights": uvidi, "insights_source": "llm"}
        return {"insights": insights_from_flags(state["metrics"]), "insights_source": "fallback"}

    def napisi(sistem: str, podaci: str) -> str:
        return model.invoke([SystemMessage(sistem), HumanMessage(podaci)]).text

    @timed("write_general_report")
    def write_general_report(state: AgentState) -> dict:
        return {"general_report": napisi(GENERAL_REPORT_SYSTEM, event_view(state["metrics"], state.get("insights"))),
                "retries": 0}

    def fan_out(state: AgentState) -> list[Send]:
        return [Send("write_team_report",
                     {"team_key": t, "metrics": state["metrics"], "insights": state.get("insights", [])})
                for t in state["metrics"]["teams"]]

    @timed("write_team_report")
    def write_team_report(zadatak: dict) -> dict:
        tekst = napisi(TEAM_REPORT_SYSTEM, team_view(zadatak["metrics"], zadatak["team_key"], zadatak["insights"]))
        return {"team_reports": {zadatak["team_key"]: tekst}}

    @timed("write_team_reports_seq")
    def write_team_reports_seq(state: AgentState) -> dict:
        m, uv = state["metrics"], state.get("insights", [])
        return {"team_reports": {t: napisi(TEAM_REPORT_SYSTEM, team_view(m, t, uv)) for t in m["teams"]}}

    def collect(state: AgentState) -> dict:
        return {}

    @timed("check")
    def check(state: AgentState) -> dict:
        greske = find_problems(state["metrics"], state.get("insights"), state["general_report"],
                               state.get("team_reports", {}), tool_results(state))
        return {"errors": greske, "issue_log": [sum(len(p) for p in greske.values())]}

    def route_after_check(state: AgentState) -> str:
        if state["errors"] and state["retries"] < MAX_RETRIES:
            return "rewrite"
        return posle_nacrta

    @timed("rewrite")
    def rewrite(state: AgentState) -> dict:
        sve = report_sources(state["metrics"], state.get("insights"), state["general_report"],
                             state.get("team_reports", {}))
        izmene = {"retries": state["retries"] + 1}
        for kljuc, problemi in state["errors"].items():
            sistem, izvor, tekst = sve[kljuc]
            odgovor = model.invoke([
                SystemMessage(sistem),
                HumanMessage(izvor),
                HumanMessage(REWRITE_INSTRUCTION.format(greske="; ".join(problemi), izvestaj=tekst)),
            ])
            if kljuc == "general":
                izmene["general_report"] = odgovor.text
            else:
                izmene.setdefault("team_reports", {})[kljuc] = odgovor.text
        return izmene

    def review(state: AgentState) -> dict:
        # pri nastavku se čvor izvršava ispočetka, pa pre interrupt() ne sme biti sporednih efekata
        odluka = interrupt({
            "general_report": state["general_report"],
            "team_reports": state.get("team_reports", {}),
            "errors": state.get("errors", {}),
        })
        akcija = odluka["akcija"]
        return {
            "decision": akcija,
            "comment": odluka.get("komentar", ""),
            "status": "REJECTED" if akcija == "odbij" else "PENDING_REVIEW",
        }

    @timed("revise")
    def revise(state: AgentState) -> dict:
        odgovor = model.invoke([
            SystemMessage(GENERAL_REPORT_SYSTEM),
            HumanMessage(event_view(state["metrics"], state.get("insights"))),
            HumanMessage(REVISE_INSTRUCTION.format(komentar=state["comment"], izvestaj=state["general_report"])),
        ])
        return {"general_report": odgovor.text, "retries": 0}

    def route_after_review(state: AgentState) -> str:
        if state["decision"] == "odobri":
            return "finalize"
        if state["decision"] == "izmeni":
            return "revise"
        return END

    @timed("finalize")
    def finalize(state: AgentState, config: RunnableConfig) -> dict:
        odgovor = client.publish_reports(state["event_key"], config["configurable"]["thread_id"],
                                         state["general_report"], state.get("team_reports", {}))
        return {"status": "PUBLISHED", "published": odgovor}

    builder = StateGraph(AgentState)
    builder.add_node("load_data", load_data)
    builder.add_node("compute_metrics", compute)
    builder.add_node("analyst_agent", analyst_agent, retry_policy=LLM_RETRY)
    builder.add_node("run_tools", run_tools)
    builder.add_node("extract_insights", extract_insights)
    builder.add_node("write_general_report", write_general_report, retry_policy=LLM_RETRY)
    builder.add_node("collect", collect)
    builder.add_node("finalize", finalize)

    builder.add_edge(START, "load_data")
    builder.add_edge("load_data", "compute_metrics")
    builder.add_edge("compute_metrics", "analyst_agent")
    builder.add_conditional_edges("analyst_agent", route_after_analyst, ["run_tools", "extract_insights"])
    builder.add_edge("run_tools", "analyst_agent")
    builder.add_edge("extract_insights", "write_general_report")

    if parallel:
        builder.add_node("write_team_report", write_team_report, retry_policy=LLM_RETRY)
        builder.add_conditional_edges("extract_insights", fan_out, ["write_team_report"])
        builder.add_edge(["write_general_report", "write_team_report"], "collect")
    else:
        builder.add_node("write_team_reports_seq", write_team_reports_seq, retry_policy=LLM_RETRY)
        builder.add_edge("write_general_report", "write_team_reports_seq")
        builder.add_edge("write_team_reports_seq", "collect")

    if with_fact_check:
        builder.add_node("check", check)
        builder.add_node("rewrite", rewrite, retry_policy=LLM_RETRY)
        builder.add_edge("collect", "check")
        builder.add_conditional_edges("check", route_after_check, ["rewrite", posle_nacrta])
        # nazad na proveru, ne na pisanje: ivica koja čeka sve grane ne bi se ponovo aktivirala
        builder.add_edge("rewrite", "check")
    else:
        builder.add_edge("collect", posle_nacrta)

    if with_review:
        builder.add_node("review", review)
        builder.add_node("revise", revise, retry_policy=LLM_RETRY)
        builder.add_conditional_edges("review", route_after_review, ["finalize", "revise", END])
        builder.add_edge("revise", "check" if with_fact_check else "review")

    builder.add_edge("finalize", END)
    return builder.compile(checkpointer=checkpointer)


def sqlite_checkpointer(path=CHECKPOINT_DB) -> SqliteSaver:
    return SqliteSaver(sqlite3.connect(str(path), check_same_thread=False))


def _config(thread_id: str, **extra) -> dict:
    return {"configurable": {"thread_id": thread_id}, **extra}


def run_payload(graph, thread_id: str) -> dict:
    stanje = graph.get_state(_config(thread_id))
    v = stanje.values
    if not v:
        raise KeyError(thread_id)
    return {
        "thread_id": thread_id,
        "event_key": v.get("event_key"),
        "waiting_for_review": "review" in stanje.next,
        "status": v.get("status", "PENDING_REVIEW" if stanje.next else None),
        "general_report": v.get("general_report"),
        "team_reports": v.get("team_reports", {}),
        "insights": v.get("insights", []),
        "errors": v.get("errors", {}),
        "metrics": v.get("metrics", {}),
        "tool_results": tool_results(v),
        "stats": {
            "retries": v.get("retries", 0),
            "tool_calls": [p["name"] for m in v.get("messages", []) for p in (getattr(m, "tool_calls", None) or [])],
            "insights_source": v.get("insights_source"),
            "issue_log": v.get("issue_log", []),
            "timings": v.get("timings", []),
        },
    }


def start_run(graph, event_key: str, thread_id: str | None = None, **config_extra) -> dict:
    thread_id = thread_id or event_key
    graph.invoke({"event_key": event_key}, _config(thread_id, **config_extra))
    return run_payload(graph, thread_id)


def resume_run(graph, thread_id: str, akcija: str, komentar: str = "") -> dict:
    graph.invoke(Command(resume={"akcija": akcija, "komentar": komentar}), _config(thread_id))
    return run_payload(graph, thread_id)


def retry_run(graph, thread_id: str) -> dict:
    """Nastavlja izvršavanje od čvora koji je pao."""
    graph.invoke(None, _config(thread_id))
    return run_payload(graph, thread_id)
