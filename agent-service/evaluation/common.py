"""Zajedničko za evaluaciju: očekivani obrasci (ground truth) po kolu i poređenje skupova."""

import json
from itertools import combinations

from agent_service.generator import FIXTURES

TIPOVI = ["RISING", "FORM_DROP", "SURPRISE_POS", "SURPRISE_NEG", "SPECIALIST", "WEAK_CATEGORY", "NEWCOMER"]


def ucitaj():
    league = json.loads((FIXTURES / "league.json").read_text(encoding="utf-8"))
    gt = json.loads((FIXTURES / "ground_truth.json").read_text(encoding="utf-8"))
    return league, gt


def ocekivano(gt: list[dict], event: dict) -> set[tuple[str, str]]:
    """Koji (tim, obrazac) parovi su NAMERNO ugrađeni i važe za ovo kolo.
    Obrasci vezani za kola (uspon, pad, iznenađenje, novajlija) važe u navedenim kolima;
    kategorije (specijalista, slaba kategorija) važe od 3. kola, kad ima dovoljno podataka."""
    igrali = {r["team"] for r in event["results"]}
    exp = set()
    for p in gt:
        if p["type"] not in TIPOVI or p["team"] not in igrali:
            continue
        if "events" in p:
            if p["season"] == event["season"] and event["number"] in p["events"]:
                exp.add((p["team"], p["type"]))
        elif event["number"] >= 3:
            exp.add((p["team"], p["type"]))
    return exp


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 1.0


def prosecni_jaccard(skupovi: list[set]) -> float:
    parovi = list(combinations(skupovi, 2))
    return round(sum(jaccard(a, b) for a, b in parovi) / len(parovi), 3) if parovi else 1.0
