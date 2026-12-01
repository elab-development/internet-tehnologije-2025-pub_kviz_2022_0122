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