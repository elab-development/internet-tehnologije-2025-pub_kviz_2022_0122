"""Alati analitičara. Model sam odlučuje DA LI i KADA da ih pozove (ReAct petlja u grafu).

Alati se prave za svako pokretanje (make_tools), jer zavise od kola koje se analizira.
Model vidi samo ime, docstring i argumente — zato su opisi pisani za model.
"""

from statistics import mean

from langchain_core.tools import tool


def make_tools(client, data: dict) -> list:
    ime_u_kljuc = {ime: k for k, ime in data["teams"].items()}
    kljuc_kola = data["event"]["key"]

    @tool
    def get_team_history(team_name: str) -> dict:
        """Istorija jednog tima: ukupni poeni po kolima u ovoj sezoni (do ovog kola) i prosek
        u PRETHODNOJ sezoni. Koristi kad želiš da uporediš trenutni rezultat tima sa ranijim
        nastupima ili sa prošlom sezonom. team_name mora biti tačan naziv tima iz podataka."""
        kljuc = ime_u_kljuc.get(team_name)
        if kljuc is None:
            return {"greska": f"Nepoznat tim: {team_name}. Dozvoljeni: {sorted(ime_u_kljuc)}"}
        h = client.get_team_history(kljuc, kljuc_kola)
        prosla = [x["points"] for x in h["previous_season"]]
        return {
            "tim": team_name,
            "ova_sezona": [{"kolo": x["event"], "poeni": x["points"]} for x in h["current_season"]],
            "prethodna_sezona_prosek": round(mean(prosla), 2) if prosla else None,
            "prethodna_sezona_kola": len(prosla),
        }

    @tool
    def get_category_ranking(category: str) -> list[dict]:
        """Rang lista timova po prosečnim poenima u JEDNOJ kategoriji (rundi), u ovoj sezoni do
        ovog kola. Koristi kad želiš da proveriš ko je najbolji ili najslabiji u nekoj oblasti.
        category mora biti jedna od kategorija iz podataka (npr. "Sport")."""
        if category not in data["categories"]:
            return [{"greska": f"Nepoznata kategorija: {category}. Dozvoljene: {data['categories']}"}]
        i = data["categories"].index(category)
        po_timu: dict[str, list[int]] = {}
        for e in data["history"]:
            for r in e["results"]:
                po_timu.setdefault(r["team"], []).append(r["points"][i])
        rang = sorted(po_timu.items(), key=lambda kv: -mean(kv[1]))
        return [{"mesto": n, "tim": data["teams"][t], "prosek": round(mean(p), 2)}
                for n, (t, p) in enumerate(rang, start=1)]

    return [get_team_history, get_category_ranking]
