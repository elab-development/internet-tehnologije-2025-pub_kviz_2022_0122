"""Deterministički sloj: sve brojeve i obrasce računa Python, a ne LLM.

Ulaz:  rezultat DataClient.get_event_data(...)
Izlaz: rečnik metrika koji ide u State grafa (polje "metrics")
Pokretanje za pregled:  uv run python -m agent_service.metrics S2K5
"""

from statistics import mean, median

# Pragovi za oznake (heuristike — namerno jednostavne i objašnjive)
RISING_SLOPE = 1.5      # uspon: trend >= +1.5 poena po kolu
FORM_DROP = 6.0         # pad forme: poslednja 3 kola bar 6 poena ispod ranijih
SURPRISE = 10.0         # iznenađenje: kolo bar 10 poena iznad/ispod proseka tima
SPECIALIST_MIN = 8.5    # specijalista: prosek u kategoriji >= 8.5 ...
WEAK_MAX = 4.0          # slaba kategorija: prosek u kategoriji <= 4.0 ...
CATEGORY_GAP = 2.0      # ... i bar 2 poena odstupanja od proseka tima


def slope(values: list[float]) -> float:
    """Trend: medijana nagiba između svih parova kola (Theil–Sen).
    Otporna je na jedno ekstremno kolo, za razliku od obične linearne regresije."""
    pairs = [(values[j] - values[i]) / (j - i) for i in range(len(values)) for j in range(i + 1, len(values))]
    return median(pairs) if pairs else 0.0


def team_metrics(team: str, totals: list[int], rounds: list[list[int]],
                 categories: list[str], returning: set[str]) -> dict:
    """Metrike jednog tima. totals/rounds su sva kola sezone do ovog, poslednje = trenutno."""
    current = totals[-1]
    earlier = totals[:-1]
    season_avg = round(mean(earlier), 2) if earlier else None

    cat_avg = {c: round(mean(r[i] for r in rounds), 2) for i, c in enumerate(categories)}
    best = max(cat_avg, key=cat_avg.get)
    worst = min(cat_avg, key=cat_avg.get)
    overall = mean(cat_avg.values())
    trend = round(slope(totals), 2)

    flags = []
    if returning and team not in returning and len(totals) == 1:
        flags.append("NEWCOMER")
    if len(totals) >= 5 and trend >= RISING_SLOPE:
        flags.append("RISING")
    base = totals[:-3]
    if len(base) >= 2 and mean(base) - mean(totals[-3:]) >= FORM_DROP:
        flags.append("FORM_DROP")
    if len(earlier) >= 2:
        if current - season_avg >= SURPRISE:
            flags.append("SURPRISE_POS")
        if season_avg - current >= SURPRISE:
            flags.append("SURPRISE_NEG")
    if len(rounds) >= 3 and cat_avg[best] >= SPECIALIST_MIN and cat_avg[best] - overall >= CATEGORY_GAP:
        flags.append("SPECIALIST")
    if len(rounds) >= 3 and cat_avg[worst] <= WEAK_MAX and overall - cat_avg[worst] >= CATEGORY_GAP:
        flags.append("WEAK_CATEGORY")

    return {
        "points": current,
        "season_avg_before": season_avg,
        "diff_vs_avg": round(current - season_avg, 2) if earlier else None,
        "last3_avg": round(mean(totals[-3:]), 2),
        "trend": trend,
        "events_played": len(totals),
        "best_category": best,
        "worst_category": worst,
        "category_avg": cat_avg,
        "flags": flags,
    }


def compute_metrics(data: dict) -> dict:
    """Metrike celog kola: opšti podaci o kolu + metrike svakog tima koji je igrao."""
    ev, cats = data["event"], data["categories"]

    # serije po timu kroz sezonu (do ovog kola)
    totals, rounds = {}, {}
    for e in data["history"]:
        for r in e["results"]:
            totals.setdefault(r["team"], []).append(sum(r["points"]))
            rounds.setdefault(r["team"], []).append(r["points"])

    ranking = sorted(ev["results"], key=lambda r: -sum(r["points"]))
    returning = set(data["returning_teams"])
    teams = {}
    for rank, r in enumerate(ranking, start=1):
        t = r["team"]
        m = team_metrics(t, totals[t], rounds[t], cats, returning)
        m["rank"] = rank
        m["name"] = data["teams"][t]
        m["rounds"] = dict(zip(cats, r["points"]))
        teams[t] = m

    cat_avg_event = {c: round(mean(r["points"][i] for r in ev["results"]), 2) for i, c in enumerate(cats)}
    return {
        "event": {
            "key": ev["key"],
            "name": ev["name"],
            "season": ev["season"],
            "number": ev["number"],
            "teams_played": len(ev["results"]),
            "avg_points": round(mean(sum(r["points"]) for r in ev["results"]), 2),
            "winner": teams[ranking[0]["team"]]["name"],
            "hardest_category": min(cat_avg_event, key=cat_avg_event.get),
            "easiest_category": max(cat_avg_event, key=cat_avg_event.get),
        },
        "teams": teams,
    }


if __name__ == "__main__":
    import json
    import sys
    from .data_client import FileDataClient

    kljuc = sys.argv[1] if len(sys.argv) > 1 else "S2K5"
    m = compute_metrics(FileDataClient().get_event_data(kljuc))
    print(json.dumps(m["event"], ensure_ascii=False, indent=2))
    for t in m["teams"].values():
        print(f'{t["rank"]}. {t["name"]:33} {t["points"]:>3}  trend {t["trend"]:>5}  oznake: {t["flags"]}')