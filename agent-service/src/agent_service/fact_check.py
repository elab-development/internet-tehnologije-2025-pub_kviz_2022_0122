"""Deterministička provera činjenica: svaki broj iz izveštaja mora da postoji u podacima
koje je model video (metrike, uvidi, rezultati alata). Bez LLM-a — brzo, besplatno i uvek isto.

Granica (bitno za odbranu): proverava BROJEVE, ne i tumačenje. Rečenicu "Zoki su u padu"
sa tačnim brojevima ne može da uhvati.
"""

import re

# broj: 25, 25.75 ili 25,75 (srpski decimalni zarez), sa opcionim znakom
BROJ = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
# Datumi nisu "brojke" koje proveravamo: 05.09.2026. i 2026-09-05 (preuzeto iz referentnog rešenja,
# gde je pravi model prepisivao datume pa je provera dizala lažne uzbune)
DATUM = re.compile(r"\b\d{1,2}\.\s?\d{1,2}\.\s?\d{4}\.?|\b\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2})?)?")


def extract_numbers(text: str) -> list[float]:
    bez_datuma = DATUM.sub(" ", text)
    return [float(b.replace(",", ".")) for b in BROJ.findall(bez_datuma)]


def allowed_numbers(*izvori: str) -> set[float]:
    """Brojevi koje model sme da koristi: sve iz tekstova koje je dobio, i njihove apsolutne vrednosti
    (npr. "-1.25" sme da se napiše kao "1,25 poena manje")."""
    brojevi = [b for izvor in izvori for b in extract_numbers(izvor)]
    return {round(b, 2) for b in brojevi} | {round(abs(b), 2) for b in brojevi}


def is_allowed(x: float, allowed: set[float]) -> bool:
    """Dozvoljeno je i zaokruživanje: 25.75 može da se napiše kao 25.8 ili 26."""
    x = abs(x)
    for a in allowed:
        if abs(x - a) < 0.051 or x == round(a) or x == round(a, 1):
            return True
    return False


def fact_check(report: str, *izvori: str) -> list[str]:
    """Vraća listu brojeva iz izveštaja kojih NEMA ni u jednom izvoru (prazna lista = sve u redu)."""
    allowed = allowed_numbers(*izvori)
    greske = []
    for x in extract_numbers(report):
        if not is_allowed(x, allowed):
            zapis = f"{x:g}"
            if zapis not in greske:
                greske.append(zapis)
    return greske
