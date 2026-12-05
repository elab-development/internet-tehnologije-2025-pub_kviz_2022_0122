"""Pogledi (views): od velikog rečnika metrika pravimo kratak, čitljiv tekst koji vidi model.

Model ne dobija ceo State, nego samo ono što mu treba za zadatak:
manje tokena, jasniji ulaz, manje prilike za grešku.
"""

FLAG_OPIS = {
    "RISING": "u usponu",
    "FORM_DROP": "pad forme",
    "SURPRISE_POS": "neočekivano dobar rezultat",
    "SURPRISE_NEG": "neočekivano loš rezultat",
    "SPECIALIST": "specijalista za najbolju kategoriju",
    "WEAK_CATEGORY": "slab u najslabijoj kategoriji",
    "NEWCOMER": "novi tim u ligi",
}


def event_view(metrics: dict, insights: list[dict] | None = None) -> str:
    """Tekstualni pregled celog kola za opšti izveštaj (i, ako postoje, uvidi analitičara)."""
    e = metrics["event"]
    linije = [
        f"Kolo: {e['name']} (sezona {e['season']}, kolo {e['number']})",
        f"Timova: {e['teams_played']}, prosek poena: {e['avg_points']}, pobednik: {e['winner']}",
        f"Najteža kategorija kola: {e['hardest_category']}, najlakša: {e['easiest_category']}",
        "",
        "Plasman (poeni od mogućih 60):",
    ]
    for t in metrics["teams"].values():
        red = f"{t['rank']}. {t['name']}: {t['points']} poena"
        if t["diff_vs_avg"] is not None:
            red += f" ({t['diff_vs_avg']:+} u odnosu na prosek sezone {t['season_avg_before']})"
        red += f"; trend {t['trend']:+} poena po kolu"
        red += (f"; najbolja kategorija {t['best_category']} ({t['category_avg'][t['best_category']]}),"
                f" najslabija {t['worst_category']} ({t['category_avg'][t['worst_category']]})")
        if t["flags"]:
            red += "; obrasci: " + ", ".join(FLAG_OPIS[f] for f in t["flags"])
        linije.append(red)
    if insights:
        linije += ["", "Ključni uvidi analitičara (po važnosti):"]
        for u in sorted(insights, key=lambda u: -u["vaznost"]):
            linije.append(f"- {u['tim']}: {u['opis']}")
    return "\n".join(linije)


def team_view(metrics: dict, team_key: str, insights: list[dict] | None = None) -> str:
    """Pregled JEDNOG tima za njegov lični izveštaj — model ne vidi ostale timove."""
    e = metrics["event"]
    t = metrics["teams"][team_key]
    linije = [
        f"Tim: {t['name']}",
        f"Kolo: {e['name']} (pobednik kola: {e['winner']}, timova: {e['teams_played']})",
        f"Plasman: {t['rank']}. mesto, {t['points']} poena od mogućih 60",
    ]
    if t["diff_vs_avg"] is not None:
        linije.append(f"Prosek tima u ranijim kolima sezone: {t['season_avg_before']} "
                      f"(ovo kolo {t['diff_vs_avg']:+})")
    linije.append(f"Trend: {t['trend']:+} poena po kolu; odigranih kola u sezoni: {t['events_played']}")
    linije.append("Poeni po rundama u ovom kolu: "
                  + ", ".join(f"{c} {p}" for c, p in t["rounds"].items()))
    linije.append(f"Najbolja kategorija u sezoni: {t['best_category']} (prosek {t['category_avg'][t['best_category']]}), "
                  f"najslabija: {t['worst_category']} (prosek {t['category_avg'][t['worst_category']]})")
    if t["flags"]:
        linije.append("Obrasci: " + ", ".join(FLAG_OPIS[f] for f in t["flags"]))
    za_tim = [u for u in insights or [] if u["tim"] == t["name"]]
    if za_tim:
        linije.append("Uvidi analitičara: " + " ".join(u["opis"] for u in za_tim))
    return "\n".join(linije)
