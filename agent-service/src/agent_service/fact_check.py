"""Deterministička provera činjenica: svaki broj iz izveštaja mora da postoji u podacima
koje je model dobio. Bez LLM-a — brzo, besplatno i uvek isto.

Granica (bitno za odbranu): proverava BROJEVE, ne i tumačenje. Rečenicu "Zoki su u padu"
sa tačnim brojevima ne može da uhvati.
"""

import re

# broj: 25, 25.75 ili 25,75 (srpski decimalni zarez), sa opcionim znakom
BROJ = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def extract_numbers(text: str) -> list[float]:
    return [float(b.replace(",", ".")) for b in BROJ.findall(text)]


def allowed_numbers(source_text: str) -> set[float]:
    """Brojevi koje model sme da koristi: sve iz teksta koji je dobio, i njihove apsolutne vrednosti
    (npr. "-1.25" sme da se napiše kao "1,25 poena manje")."""
    brojevi = extract_numbers(source_text)
    return {round(b, 2) for b in brojevi} | {round(abs(b), 2) for b in brojevi}


def is_allowed(x: float, allowed: set[float]) -> bool:
    """Dozvoljeno je i zaokruživanje: 25.75 može da se napiše kao 25.8 ili 26."""
    x = abs(x)
    for a in allowed:
        if abs(x - a) < 0.051 or x == round(a) or x == round(a, 1):
            return True
    return False


def fact_check(report: str, source_text: str) -> list[str]:
    """Vraća listu brojeva iz izveštaja kojih NEMA u izvornim podacima (prazna lista = sve u redu)."""
    allowed = allowed_numbers(source_text)
    greske = []
    for x in extract_numbers(report):
        if not is_allowed(x, allowed):
            zapis = f"{x:g}"
            if zapis not in greske:
                greske.append(zapis)
    return greske
