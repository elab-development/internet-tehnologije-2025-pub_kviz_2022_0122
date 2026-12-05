"""Izvor podataka za agenta.

Graf i alati ne znaju ODAKLE dolaze podaci — samo pozivaju metode klijenta.
  FileDataClient  — čita fixtures/league.json (razvoj, testovi, evaluacija)
  HttpDataClient  — (S12) zove interne rute Next.js-a, sa ISTIM metodama
"""

import json
from pathlib import Path

from .generator import FIXTURES


class FileDataClient:
    def __init__(self, path: Path = FIXTURES / "league.json"):
        self.league = json.loads(path.read_text(encoding="utf-8"))

    def get_event_data(self, event_key: str) -> dict:
        """Sve što treba za analizu jednog kola: to kolo i sva kola iste sezone do njega."""
        L = self.league
        ev = next((e for e in L["events"] if e["key"] == event_key), None)
        if ev is None:
            raise ValueError(f"Nepoznato kolo: {event_key}")

        history = [e for e in L["events"] if e["season"] == ev["season"] and e["number"] <= ev["number"]]

        # timovi koji su igrali u nekoj RANIJOJ sezoni (da bismo prepoznali novajlije)
        seasons = [s["key"] for s in L["seasons"]]
        earlier = seasons[: seasons.index(ev["season"])]
        returning = sorted({r["team"] for e in L["events"] if e["season"] in earlier for r in e["results"]})

        return {
            "event": ev,
            "categories": L["categories"],
            "teams": {t["key"]: t["name"] for t in L["teams"]},
            "history": history,
            "returning_teams": returning,
        }
    def get_team_history(self, team_key: str, until_event_key: str) -> dict:
        """Ukupni poeni tima po kolima: tekuća sezona (do zadatog kola) i cela prethodna sezona."""
        L = self.league
        ev = next(e for e in L["events"] if e["key"] == until_event_key)
        seasons = [s["key"] for s in L["seasons"]]
        i = seasons.index(ev["season"])
        prethodna = seasons[i - 1] if i > 0 else None

        def niz(sezona: str, do_kola: int | None = None) -> list[dict]:
            return [{"event": e["key"], "points": sum(r["points"])}
                    for e in L["events"]
                    if e["season"] == sezona and (do_kola is None or e["number"] <= do_kola)
                    for r in e["results"] if r["team"] == team_key]

        return {
            "team": team_key,
            "current_season": niz(ev["season"], ev["number"]),
            "previous_season": niz(prethodna) if prethodna else [],
        }
