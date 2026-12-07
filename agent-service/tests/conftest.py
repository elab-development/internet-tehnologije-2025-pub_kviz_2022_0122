import json

import httpx
import pytest

from agent_service.generator import FIXTURES


@pytest.fixture
def lazna_aplikacija():
    """Lažne interne rute aplikacije nad podacima iz league.json."""
    L = json.loads((FIXTURES / "league.json").read_text(encoding="utf-8"))
    tim_id = {t["key"]: i for i, t in enumerate(L["teams"], start=1)}
    sezona_id = {s["key"]: i for i, s in enumerate(L["seasons"], start=1)}
    kola = [{"id": i, "name": e["name"], "theme": e["theme"], "date": e["date"],
             "season_id": sezona_id[e["season"]], "season_name": e["season"], "number": e["number"],
             "results": [{"team_id": tim_id[r["team"]], "points": dict(zip(L["categories"], r["points"])),
                          "total": sum(r["points"])} for r in e["results"]]}
            for i, e in enumerate(L["events"], start=1)]
    objavljeno = []

    def obradi(zahtev: httpx.Request) -> httpx.Response:
        if zahtev.headers.get("x-service-key") != "tajna":
            return httpx.Response(401, json={"error": "Neispravan servisni ključ"})
        delovi = zahtev.url.path.strip("/").split("/")
        event_id = int(delovi[3])
        if delovi[-1] == "analysis-data":
            do = [k for k in kola if k["id"] <= event_id]
            info = {k: v for k, v in do[-1].items() if k != "results"}
            return httpx.Response(200, json={"event": info, "categories": L["categories"], "max_points_per_round": 10,
                                             "teams": [{"id": i, "name": t["name"]} for t, i in
                                                       zip(L["teams"], tim_id.values())],
                                             "events": do})
        if delovi[-1] == "publish":
            objavljeno.append(json.loads(zahtev.content))
            return httpx.Response(200, json={"published": 1, "target": f"/events/{event_id}"})
        return httpx.Response(404)

    return httpx.MockTransport(obradi), objavljeno
