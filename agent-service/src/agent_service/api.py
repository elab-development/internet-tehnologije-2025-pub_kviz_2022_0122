"""HTTP API agentskog servisa.

POST /runs, POST /runs/{thread_id}/resume, GET /runs/{thread_id}, GET /health
Pokretanje: uv run uvicorn agent_service.api:app --port 8000
"""

import uuid

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from . import config
from .graph import build_graph, resume_run, run_payload, sqlite_checkpointer, start_run

AKCIJE = {"approve": "odobri", "revise": "izmeni", "reject": "odbij"}


class RunRequest(BaseModel):
    event_id: int


class ResumeRequest(BaseModel):
    action: str  # approve | revise | reject
    comment: str = ""
    target: str = "general"


def to_api(p: dict) -> dict:
    """Pretvara stanje grafa u format AgentRun koji očekuje aplikacija."""
    if p["waiting_for_review"]:
        status = "PENDING_REVIEW"
    else:
        status = {"PUBLISHED": "APPROVED", "REJECTED": "REJECTED"}.get(p["status"], "FAILED")
    timovi = p["metrics"].get("teams", {})
    return {
        "thread_id": p["thread_id"],
        "event_id": int(p["event_key"]) if str(p["event_key"]).isdigit() else p["event_key"],
        "status": status,
        "general_report": p["general_report"] or "",
        "team_reports": [{"team_id": int(k) if k.isdigit() else k, "team": timovi.get(k, {}).get("name", ""),
                          "content": tekst} for k, tekst in p["team_reports"].items()],
        "insights": [{"team": u["tim"], "type": u["tip"], "statement": u["opis"], "evidence": []}
                     for u in p["insights"]],
        "issues": [{"report": izvestaj, "kind": "missing_winner" if "pobednik" in poruka else "unknown_number",
                    "number": None, "message": poruka}
                   for izvestaj, poruke in p["errors"].items() for poruka in poruke],
        "metrics": p["metrics"],
        "stats": {**p["stats"], "review_round": 0},
    }


def create_app(client=None, model=None, checkpointer=None) -> FastAPI:
    graf = build_graph(client or config.make_client(), model or config.make_model(),
                       checkpointer or sqlite_checkpointer())

    def proveri_kljuc(x_service_key: str | None = Header(default=None)) -> None:
        if not config.SERVICE_KEY or x_service_key != config.SERVICE_KEY:
            raise HTTPException(status_code=401, detail="Neispravan servisni ključ")

    app = FastAPI(title="Pub Kviz agent-service")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/runs", dependencies=[Depends(proveri_kljuc)])
    def pokreni(telo: RunRequest) -> dict:
        thread_id = f"event-{telo.event_id}-{uuid.uuid4().hex[:8]}"
        try:
            return to_api(start_run(graf, str(telo.event_id), thread_id))
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        except httpx.HTTPStatusError as e:
            raise HTTPException(status_code=422, detail=e.response.json().get("error", "Nema podataka za kolo")) from e
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail="Aplikacija (Next.js) nije dostupna agentu") from e

    @app.post("/runs/{thread_id}/resume", dependencies=[Depends(proveri_kljuc)])
    def nastavi(thread_id: str, telo: ResumeRequest) -> dict:
        stanje = graf.get_state({"configurable": {"thread_id": thread_id}})
        if not stanje.values:
            raise HTTPException(status_code=404, detail="Nepoznato pokretanje")
        if not stanje.next:
            raise HTTPException(status_code=409, detail="Pokretanje je već završeno")
        if telo.action not in AKCIJE:
            raise HTTPException(status_code=422, detail="Nepoznata akcija")
        return to_api(resume_run(graf, thread_id, AKCIJE[telo.action], telo.comment))

    @app.get("/runs/{thread_id}", dependencies=[Depends(proveri_kljuc)])
    def stanje(thread_id: str) -> dict:
        try:
            return to_api(run_payload(graf, thread_id))
        except KeyError as e:
            raise HTTPException(status_code=404, detail="Nepoznato pokretanje") from e

    return app


def __getattr__(ime: str):
    # aplikacija se pravi tek kada je uvicorn zatraži
    if ime == "app":
        return create_app()
    raise AttributeError(ime)
