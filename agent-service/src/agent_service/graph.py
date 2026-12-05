"""LangGraph graf agenta za analitiku kola.

    START → load_data → compute_metrics → analyst_agent ⇄ run_tools        (ReAct, najviše MAX_TOOL_ROUNDS)
          → extract_insights                                              (structured output, + rezervni put)
          → [write_general_report | write_team_report × N (Send)] → collect   (paralelno, čeka sve)
          → check ⇄ rewrite                                               (provera činjenica, najviše MAX_RETRIES)
          → review ⏸ (interrupt) → odobri → finalize → END
                                 → izmeni → revise → check ...
                                 → odbij  → END

Prekidači u build_graph (za eksperimente u poglavlju 5):
    with_fact_check=False  → bez provere i prepravki
    parallel=False         → izveštaji timova jedan za drugim (poređenje brzine)
    with_review=False      → bez čoveka: posle provere odmah finalize
"""

import operator
import sqlite3
import time
from functools import wraps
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
from .views import FLAG_OPIS, event_view, team_view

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
    insights_source: str    # "llm" ili "fallback" (uvidi napravljeni iz oznaka metrika)
    general_report: str     # opšti izveštaj kola (Markdown)
    team_reports: Annotated[dict[str, str], merge_reports]   # {"T4": "tekst za Team Priboj", ...}
    errors: dict[str, list[str]]   # {"general" ili ključ tima: [opisi problema]}; prazno = sve tačno
    issue_log: Annotated[list[int], operator.add]   # broj problema posle SVAKE provere → vidi se da li petlja konvergira
    retries: int            # koliko puta je izveštaj prepravljan zbog grešaka
    decision: str           # odluka organizatora: "odobri" | "izmeni" | "odbij"
    comment: str            # komentar organizatora uz "izmeni"
    status: str             # "PENDING_REVIEW" | "PUBLISHED" | "REJECTED"
    timings: Annotated[list[dict], operator.add]    # trajanje svakog čvora, za merenje u poglavlju 5


def timed(ime: str):
    """Dekorator: meri koliko je čvor trajao i dopisuje to u stanje (polje timings)."""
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
    """Rezervni put: ako model ne vrati ispravne uvide, pravimo ih direktno iz oznaka metrika."""
    uvidi = []
    for t in metrics["teams"].values():
        for f in t["flags"]:
            uvidi.append({"tim": t["name"], "tip": f, "vaznost": 3, "opis": f"{t['name']}: {FLAG_OPIS[f]}."})
    return uvidi[:6]


def report_sources(metrics: dict, insights: list[dict] | None, general_report: str,
                   team_reports: dict[str, str]) -> dict[str, tuple[str, str, str]]:
    """Za svaki tekst: (sistemska poruka, ono što je model video, sam tekst)."""
    parovi = {"general": (GENERAL_REPORT_SYSTEM, event_view(metrics, insights), general_report)}
    for t, tekst in team_reports.items():
        parovi[t] = (TEAM_REPORT_SYSTEM, team_view(metrics, t, insights), tekst)
    return parovi


def find_problems(metrics: dict, insights: list[dict] | None, general_report: str,
                  team_reports: dict[str, str], tool_results: list[str]) -> dict[str, list[str]]:
    """Provera svih izveštaja (bez modela). Isto pravilo koristi i čvor check i evaluacija.
    Broj mora postojati u onome što je model video ili u rezultatima alata; opšti izveštaj mora da pomene pobednika."""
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
    """Sklapa graf. client = izvor podataka, model = LLM, checkpointer = gde se čuva stanje.
    Sve se PROSLEĐUJE spolja, pa u testovima dajemo lažni model, fajl i privremenu bazu."""

    posle_nacrta = "review" if with_review else "finalize"

    # ---------- podaci i metrike (bez modela) ----------
    @timed("load_data")
    def load_data(state: AgentState) -> dict:
        return {"data": client.get_event_data(state["event_key"])}

    @timed("compute_metrics")
    def compute(state: AgentState) -> dict:
        metrics = compute_metrics(state["data"])
        return {
            "metrics": metrics,
            # nov razgovor za analitičara (RemoveMessage briše eventualni stari iz istog predmeta)
            "messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES),
                         SystemMessage(ANALYST_SYSTEM), HumanMessage(event_view(metrics))],
        }

    # ---------- analitičar (ReAct) ----------
    @timed("analyst_agent")
    def analyst_agent(state: AgentState) -> dict:
        """Model čita metrike i SAM odlučuje: pozovi alat ili napiši beleške."""
        alati = make_tools(client, state["data"])
        odgovor = model.bind_tools(alati).invoke(state["messages"])
        return {"messages": [odgovor]}

    @timed("run_tools")
    def run_tools(state: AgentState) -> dict:
        """Izvršava alate koje je model tražio (isto kao for petlja iz v2/v3)."""
        alati = {t.name: t for t in make_tools(client, state["data"])}
        return {"messages": [alati[p["name"]].invoke(p) for p in state["messages"][-1].tool_calls]}

    def route_after_analyst(state: AgentState) -> str:
        krugova = sum(1 for m in state["messages"] if getattr(m, "tool_calls", None))
        if state["messages"][-1].tool_calls and krugova <= MAX_TOOL_ROUNDS:
            return "run_tools"
        return "extract_insights"

    @timed("extract_insights")
    def extract_insights(state: AgentState) -> dict:
        """Structured output: beleške analitičara → lista Uvid objekata.
        Ako model ne vrati ispravnu strukturu, koristi se rezervni put (oznake iz metrika)."""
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

    # ---------- pisanje izveštaja ----------
    def napisi(sistem: str, podaci: str) -> str:
        return model.invoke([SystemMessage(sistem), HumanMessage(podaci)]).text

    @timed("write_general_report")
    def write_general_report(state: AgentState) -> dict:
        return {"general_report": napisi(GENERAL_REPORT_SYSTEM, event_view(state["metrics"], state.get("insights"))),
                "retries": 0}

    def fan_out(state: AgentState) -> list[Send]:
        """Dinamička ivica: po jedan zadatak write_team_report za SVAKI tim koji je igrao."""
        return [Send("write_team_report",
                     {"team_key": t, "metrics": state["metrics"], "insights": state.get("insights", [])})
                for t in state["metrics"]["teams"]]

    @timed("write_team_report")
    def write_team_report(zadatak: dict) -> dict:
        """Jedna paralelna kopija: dobija SAMO svoj zadatak iz Send-a, ne ceo State."""
        tekst = napisi(TEAM_REPORT_SYSTEM, team_view(zadatak["metrics"], zadatak["team_key"], zadatak["insights"]))
        return {"team_reports": {zadatak["team_key"]: tekst}}

    @timed("write_team_reports_seq")
    def write_team_reports_seq(state: AgentState) -> dict:
        """Isti posao, ali jedan tim za drugim — postoji samo za poređenje brzine (parallel=False)."""
        m, uv = state["metrics"], state.get("insights", [])
        return {"team_reports": {t: napisi(TEAM_REPORT_SYSTEM, team_view(m, t, uv)) for t in m["teams"]}}

    def collect(state: AgentState) -> dict:
        """Tačka spajanja: izvršava se tek kad su GOTOVI opšti izveštaj i svi izveštaji timova."""
        return {}

    # ---------- provera i prepravka ----------
    @timed("check")
    def check(state: AgentState) -> dict:
        """Bez modela: svaki izveštaj naspram onoga što je njegov poziv modela video + rezultata alata."""
        greske = find_problems(state["metrics"], state.get("insights"), state["general_report"],
                               state.get("team_reports", {}), tool_results(state))
        return {"errors": greske, "issue_log": [sum(len(p) for p in greske.values())]}

    def route_after_check(state: AgentState) -> str:
        if state["errors"] and state["retries"] < MAX_RETRIES:
            return "rewrite"
        return posle_nacrta        # tačno, ili su pokušaji potrošeni → odlučuje čovek (ili finalize)

    @timed("rewrite")
    def rewrite(state: AgentState) -> dict:
        """Prepravka zbog GREŠAKA — samo tekstovi koji imaju probleme."""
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

    # ---------- čovek u toku ----------
    def review(state: AgentState) -> dict:
        """Pauza: graf staje i čeka odluku organizatora.
        PAŽNJA: pri nastavku se ovaj čvor izvršava ISPOČETKA — iznad interrupt() ništa sa sporednim efektom."""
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
        """Prepravka po KOMENTARU organizatora. Posle nje ide ponovo provera brojeva."""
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
    def finalize(state: AgentState) -> dict:
        """Odobreno. (Integracija: ovde agent poziva aplikaciju da objavi izveštaje.)"""
        return {"status": "PUBLISHED"}

    # ---------- sklapanje grafa ----------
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
    builder.add_edge("run_tools", "analyst_agent")                                # ReAct petlja
    builder.add_edge("extract_insights", "write_general_report")

    if parallel:
        builder.add_node("write_team_report", write_team_report, retry_policy=LLM_RETRY)
        builder.add_conditional_edges("extract_insights", fan_out, ["write_team_report"])
        builder.add_edge(["write_general_report", "write_team_report"], "collect")   # čekaj SVE grane
    else:
        builder.add_node("write_team_reports_seq", write_team_reports_seq, retry_policy=LLM_RETRY)
        builder.add_edge("write_general_report", "write_team_reports_seq")
        builder.add_edge("write_team_reports_seq", "collect")

    if with_fact_check:
        builder.add_node("check", check)
        builder.add_node("rewrite", rewrite, retry_policy=LLM_RETRY)
        builder.add_edge("collect", "check")
        builder.add_conditional_edges("check", route_after_check, ["rewrite", posle_nacrta])
        builder.add_edge("rewrite", "check")      # NE nazad u pisanje: ivica "čekaj sve" ne bi okinula ponovo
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


# ---------- pokretanje spolja (CLI, evaluacija, kasnije FastAPI) ----------
def _config(thread_id: str, **extra) -> dict:
    return {"configurable": {"thread_id": thread_id}, **extra}


def run_payload(graph, event_key: str, thread_id: str | None = None) -> dict:
    """Trenutno stanje predmeta u obliku pogodnom za ispis ili HTTP odgovor."""
    stanje = graph.get_state(_config(thread_id or event_key))
    v = stanje.values
    return {
        "event_key": event_key,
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
    """thread_id = "broj predmeta" (podrazumevano: ključ kola). config_extra npr. callbacks=[...]."""
    graph.invoke({"event_key": event_key}, _config(thread_id or event_key, **config_extra))
    return run_payload(graph, event_key, thread_id)


def resume_run(graph, event_key: str, akcija: str, komentar: str = "") -> dict:
    graph.invoke(Command(resume={"akcija": akcija, "komentar": komentar}), _config(event_key))
    return run_payload(graph, event_key)


def retry_run(graph, event_key: str) -> dict:
    """Nastavak posle greške (npr. 503): ponavlja samo čvor koji je pao."""
    graph.invoke(None, _config(event_key))
    return run_payload(graph, event_key)
