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


def event_view(metrics: dict) -> str:
    """Tekstualni pregled celog kola za opšti izveštaj."""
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
    return "\n".join(linije)
