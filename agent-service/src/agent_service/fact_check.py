"""Provera da li svaki broj iz izveštaja postoji u podacima koje je model dobio."""

import re

# 25, 25.75 ili 25,75, sa opcionim znakom
BROJ = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
# datumi (05.09.2026. i 2026-09-05) se ne proveravaju
DATUM = re.compile(r"\b\d{1,2}\.\s?\d{1,2}\.\s?\d{4}\.?|\b\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2})?)?")


def extract_numbers(text: str) -> list[float]:
    bez_datuma = DATUM.sub(" ", text)
    return [float(b.replace(",", ".")) for b in BROJ.findall(bez_datuma)]


def allowed_numbers(*izvori: str) -> set[float]:
    """Brojevi iz izvora i njihove apsolutne vrednosti."""
    brojevi = [b for izvor in izvori for b in extract_numbers(izvor)]
    return {round(b, 2) for b in brojevi} | {round(abs(b), 2) for b in brojevi}


def is_allowed(x: float, allowed: set[float]) -> bool:
    """Dozvoljava zaokruživanje na jednu decimalu ili ceo broj."""
    x = abs(x)
    for a in allowed:
        if abs(x - a) < 0.051 or x == round(a) or x == round(a, 1):
            return True
    return False


def fact_check(report: str, *izvori: str) -> list[str]:
    """Vraća brojeve iz izveštaja kojih nema ni u jednom izvoru."""
    allowed = allowed_numbers(*izvori)
    greske = []
    for x in extract_numbers(report):
        if not is_allowed(x, allowed):
            zapis = f"{x:g}"
            if zapis not in greske:
                greske.append(zapis)
    return greske
