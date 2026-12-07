"""Izvori podataka za agenta: lokalni fajl (FileDataClient) i interni API aplikacije (HttpDataClient)."""

import json
from pathlib import Path

import httpx

from .generator import FIXTURES


def event_data(events: list[dict], target_key: str, categories: list[str], teams: dict[str, str]) -> dict:
    """Podaci za analizu kola: to kolo i prethodna kola iste sezone."""
    ev = next((e for e in events if e["key"] == target_key), None)
    if ev is None:
        raise ValueError(f"Nepoznato kolo: {target_key}")
    do_cilja = events[: events.index(ev) + 1]
    history = [e for e in do_cilja if e["season"] == ev["season"]]
    # timovi iz ranijih sezona, za prepoznavanje novajlija
    returning = sorted({r["team"] for e in do_cilja if e["season"] != ev["season"] for r in e["results"]})
    return {"event": ev, "categories": categories, "teams": teams, "history": history, "returning_teams": returning}


def team_history(events: list[dict], team_key: str, target_key: str) -> dict:
    """Poeni tima po kolima u tekućoj i prethodnoj sezoni."""
    ev = next(e for e in events if e["key"] == target_key)
    do_cilja = events[: events.index(ev) + 1]
    sezone = list(dict.fromkeys(e["season"] for e in do_cilja))
    i = sezone.index(ev["season"])
    prethodna = sezone[i - 1] if i > 0 else None

    def niz(sezona: str) -> list[dict]:
        return [{"event": e["key"], "points": sum(r["points"])}
                for e in do_cilja if e["season"] == sezona
                for r in e["results"] if r["team"] == team_key]

    return {"team": team_key, "current_season": niz(ev["season"]),
            "previous_season": niz(prethodna) if prethodna else []}


class FileDataClient:
    def __init__(self, path: Path = FIXTURES / "league.json"):
        self.league = json.loads(path.read_text(encoding="utf-8"))
        self.teams = {t["key"]: t["name"] for t in self.league["teams"]}

    def get_event_data(self, event_key: str) -> dict:
        return event_data(self.league["events"], event_key, self.league["categories"], self.teams)

    def get_team_history(self, team_key: str, until_event_key: str) -> dict:
        return team_history(self.league["events"], team_key, until_event_key)

    def publish_reports(self, event_key: str, thread_id: str, general_report: str, team_reports: dict) -> dict:
        """U režimu fajla objava se samo potvrđuje."""
        return {"published": 1 + len(team_reports), "target": "fajl (bez aplikacije)"}


def bundle_to_events(bundle: dict) -> tuple[list[dict], list[str], dict[str, str]]:
    """Pretvara odgovor interne rute analysis-data u format iz league.json."""
    cats = bundle["categories"]
    events = [{
        "key": str(e["id"]),
        "season": str(e["season_id"]),
        "number": e["number"],
        "name": e["name"],
        "results": [{"team": str(r["team_id"]), "points": [r["points"].get(c, 0) for c in cats]}
                    for r in e["results"]],
    } for e in bundle["events"]]
    return events, cats, {str(t["id"]): t["name"] for t in bundle["teams"]}


class HttpDataClient:
    """Čita podatke i objavljuje izveštaje preko internih ruta aplikacije."""

    def __init__(self, base_url: str, service_key: str, timeout: float = 30):
        self.http = httpx.Client(base_url=base_url, headers={"x-service-key": service_key}, timeout=timeout)
        self._cache: dict[str, tuple] = {}

    def _events(self, event_key: str) -> tuple:
        if event_key not in self._cache:
            odgovor = self.http.get(f"/api/internal/events/{event_key}/analysis-data")
            odgovor.raise_for_status()
            self._cache[event_key] = bundle_to_events(odgovor.json())
        return self._cache[event_key]

    def get_event_data(self, event_key: str) -> dict:
        events, cats, teams = self._events(event_key)
        return event_data(events, event_key, cats, teams)

    def get_team_history(self, team_key: str, until_event_key: str) -> dict:
        events, _, _ = self._events(until_event_key)
        return team_history(events, team_key, until_event_key)

    def publish_reports(self, event_key: str, thread_id: str, general_report: str, team_reports: dict) -> dict:
        odgovor = self.http.post(f"/api/internal/events/{event_key}/reports/publish", json={
            "thread_id": thread_id,
            "general_report": general_report,
            "team_reports": [{"team_id": int(t), "content": tekst} for t, tekst in team_reports.items()],
        })
        odgovor.raise_for_status()
        return odgovor.json()
