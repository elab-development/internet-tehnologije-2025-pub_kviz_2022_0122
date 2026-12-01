"""Generator sintetičkih podataka lige sa namerno ugrađenim obrascima.

Pravi dva fajla u agent-service/fixtures/:
  league.json        — podaci (timovi, sezone, kola, poeni po rundama)
  ground_truth.json  — koji obrazac je ugrađen kod kog tima i u kom kolu

Pokretanje:  uv run python -m agent_service.generator
"""

import random
from datetime import datetime, timedelta
from pathlib import Path

# ---------- 1) OSNOVNI PODACI ----------
CATEGORIES = ["Opšte znanje", "Geografija", "Istorija", "Sport", "Muzika", "Film i serije"]
MAX_POINTS = 10          # 10 pitanja po rundi → najviše 10 poena
SEED = 2026              # fiksno seme → svako pokretanje daje ISTE podatke

# Folder fixtures/: dva nivoa iznad ovog fajla (agent_service → src → agent-service)
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"

# Osnovna "snaga" tima po kategoriji = koliko poena PROSEČNO osvaja u toj rundi.
# Redosled brojeva prati CATEGORIES: Opšte, Geografija, Istorija, Sport, Muzika, Film
TEAMS = {
    "T1": ("Beogradski Fantom", [8.0, 8.0, 8.0, 7.0, 8.0, 8.0]),                 # stabilan favorit
    "T2": ("Zoki i ekipa", [6.0, 6.0, 6.0, 6.0, 6.0, 6.0]),                      # uspon u 2. sezoni
    "T3": ("Maxbet premium partner evrolige", [7.5, 7.0, 7.5, 7.0, 7.5, 7.5]),   # pad forme krajem 2. sezone
    "T4": ("Team Priboj", [5.5, 5.5, 5.5, 9.5, 3.0, 6.0]),                       # sport 9.5, muzika 3.0
    "T5": ("Team Cacak", [4.5, 4.0, 4.5, 4.5, 4.5, 4.0]),                        # autsajder sa iznenađenjem
    "T6": ("Kviz Majstori", [6.5, 7.0, 6.0, 6.0, 7.0, 6.5]),                     # novajlija od 2. sezone
}

# ---------- 2) SEZONE I KOLA ----------
SEASONS = [
    {"key": "S1", "name": "Proleće 2026", "is_active": False, "start": "2026-03-07T19:00:00"},
    {"key": "S2", "name": "Jesen 2026", "is_active": True, "start": "2026-08-01T19:00:00"},
]
EVENTS_PER_SEASON = 8

# (naziv, tema, mesto) za kolo 1..8 — isti raspored u obe sezone
EVENT_NAMES = [
    ("Otvaranje sezone", "Opšte znanje", "Kafana Druga kuća"),
    ("Filmsko veče", "Domaća i strana kinematografija", "Pub Lazino Tele"),
    ("Sportski maraton", "Istorija sporta", "Sport Caffe"),
    ("Muzički izazov", "Rok i pop muzika", "Pub Lazino Tele"),
    ("Putopisno kolo", "Geografija i putovanja", "Sky Caffe"),
    ("Istorijski maraton", "Svetska i domaća istorija", "Sport Caffe"),
    ("Veče opšte kulture", "Miks kategorija", "Cinema Caffe"),
    ("Finale sezone", "Miks kategorija", "Grand Hall"),
]

NEWCOMER = "T6"                                      # igra tek od 2. sezone
ABSENCES = {("S1", 3): ["T5"], ("S2", 2): ["T4"]}    # (sezona, kolo) -> timovi koji nisu došli


# ---------- 3) UGRAĐENI OBRASCI ----------
def bonus(tim: str, sezona: str, kolo: int) -> float:
    """Dodatak po rundi koji pravi obrazac. Množi se sa 6 rundi u ukupnom zbiru kola."""
    if tim == "T2" and sezona == "S2":                  # USPON: svako kolo +0.25 po rundi (+1.5 ukupno)
        return -0.5 + 0.25 * (kolo - 1)
    if tim == "T3" and sezona == "S2" and kolo >= 6:    # PAD FORME: poslednja 3 kola -1.5 po rundi (-9 ukupno)
        return -1.5
    if tim == "T5" and sezona == "S2" and kolo == 5:    # IZNENAĐENJE: jedno kolo +3 po rundi (+18 ukupno)
        return 3.0
    return 0.0


# Ground truth: šta je NAMERNO ugrađeno, da bismo kasnije merili da li ga agent pronađe
GROUND_TRUTH = [
    {"type": "RISING", "team": "T2", "season": "S2", "events": [1, 2, 3, 4, 5, 6, 7, 8],
     "opis": "Zoki i ekipa su u usponu tokom cele 2. sezone"},
    {"type": "FORM_DROP", "team": "T3", "season": "S2", "events": [6, 7, 8],
     "opis": "Maxbet je u padu forme u poslednja 3 kola 2. sezone"},
    {"type": "SURPRISE_POS", "team": "T5", "season": "S2", "events": [5],
     "opis": "Team Cacak je u 5. kolu 2. sezone imao neočekivano dobar rezultat"},
    {"type": "SPECIALIST", "team": "T4", "category": "Sport",
     "opis": "Team Priboj je specijalista za sport"},
    {"type": "WEAK_CATEGORY", "team": "T4", "category": "Muzika",
     "opis": "Team Priboj je slab u muzici"},
    {"type": "NEWCOMER", "team": "T6", "season": "S2", "events": [1],
     "opis": "Kviz Majstori igraju prvi put u 2. sezoni"},
    {"type": "STABLE", "team": "T1",
     "opis": "Beogradski Fantom je stabilan, bez trenda"},
]


# ---------- 4) POENI ZA JEDNU RUNDU ----------
def round_points(rng: random.Random, snaga: float, bonus: float = 0.0) -> int:
    """Poeni tima u jednoj rundi: snaga + bonus obrasca + malo slučajnosti, ograničeno na 0–10."""
    vrednost = snaga + bonus + rng.gauss(0, 1.0)
    return max(0, min(MAX_POINTS, round(vrednost)))


# ---------- 5) CELA LIGA ----------
def generate(seed: int = SEED) -> tuple[dict, list[dict]]:
    """Vraća (league, ground_truth). Isto seme → isti podaci."""
    rng = random.Random(seed)
    events = []

    for season in SEASONS:
        start = datetime.fromisoformat(season["start"])
        for n in range(1, EVENTS_PER_SEASON + 1):
            results = []
            for tim, (ime, snaga) in TEAMS.items():
                if tim == NEWCOMER and season["key"] == "S1":
                    continue                                     # novajlija ne igra 1. sezonu
                if tim in ABSENCES.get((season["key"], n), []):
                    continue                                     # tim nije došao na ovo kolo
                b = bonus(tim, season["key"], n)
                poeni = [round_points(rng, s, b) for s in snaga]  # 6 rundi
                results.append({"team": tim, "points": poeni})

            naziv, tema, mesto = EVENT_NAMES[n - 1]
            events.append({
                "key": f"{season['key']}K{n}",                   # npr. "S2K5"
                "season": season["key"],
                "number": n,
                "name": f"{naziv} ({season['name']})",
                "theme": tema,
                "location": mesto,
                "date": (start + timedelta(weeks=2 * (n - 1))).isoformat(),   # kolo na 2 nedelje
                "price": "600",
                "capacity": 40,
                "results": results,
            })

    league = {
        "meta": {"seed": seed},
        "league": {"name": "Srpska Pab Kviz Liga"},
        "categories": CATEGORIES,
        "max_points_per_round": MAX_POINTS,
        "teams": [{"key": k, "name": ime} for k, (ime, _) in TEAMS.items()],
        "seasons": [{"key": s["key"], "name": s["name"], "is_active": s["is_active"]} for s in SEASONS],
        "events": events,
    }
    return league, GROUND_TRUTH


# ---------- 6) UPIS U FAJLOVE ----------
def main() -> None:
    import json
    league, gt = generate()
    FIXTURES.mkdir(exist_ok=True)
    (FIXTURES / "league.json").write_text(json.dumps(league, ensure_ascii=False, indent=2), encoding="utf-8")
    (FIXTURES / "ground_truth.json").write_text(json.dumps(gt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Upisano: {len(league['events'])} kola, {len(gt)} obrazaca → {FIXTURES}")


if __name__ == "__main__":
    main()