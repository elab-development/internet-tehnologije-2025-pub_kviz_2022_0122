import httpx
import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from agent_service import api, config
from agent_service.data_client import HttpDataClient
from tests.test_graph import LazniModel

ZAGLAVLJE = {"x-service-key": "tajna"}


@pytest.fixture
def klijent(lazna_aplikacija, monkeypatch):
    transport, objavljeno = lazna_aplikacija
    monkeypatch.setattr(config, "SERVICE_KEY", "tajna")
    podaci = HttpDataClient("http://app", "tajna")
    podaci.http = httpx.Client(base_url="http://app", headers=ZAGLAVLJE, transport=transport)
    app = api.create_app(client=podaci, model=LazniModel(), checkpointer=InMemorySaver())
    return TestClient(app), objavljeno


def test_bez_kljuca_401(klijent):
    c, _ = klijent
    assert c.post("/runs", json={"event_id": 13}).status_code == 401


def test_ceo_tok_preko_http(klijent):
    c, objavljeno = klijent
    run = c.post("/runs", json={"event_id": 13}, headers=ZAGLAVLJE).json()
    assert run["status"] == "PENDING_REVIEW" and run["event_id"] == 13
    assert {r["team"] for r in run["team_reports"]} >= {"Team Priboj", "Team Cacak"}
    assert run["insights"][0] == {"team": "Team Cacak", "type": "SURPRISE_POS",
                                  "statement": "Team Cacak je osvojio 44 poena.", "evidence": []}

    kraj = c.post(f"/runs/{run['thread_id']}/resume", json={"action": "approve"}, headers=ZAGLAVLJE).json()
    assert kraj["status"] == "APPROVED"
    assert objavljeno and objavljeno[0]["thread_id"] == run["thread_id"]

    ponovo = c.post(f"/runs/{run['thread_id']}/resume", json={"action": "approve"}, headers=ZAGLAVLJE)
    assert ponovo.status_code == 409


def test_nepoznato_pokretanje_404(klijent):
    c, _ = klijent
    assert c.get("/runs/nepostoji", headers=ZAGLAVLJE).status_code == 404
