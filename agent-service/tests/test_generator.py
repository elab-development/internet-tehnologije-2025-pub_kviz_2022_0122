from agent_service.generator import generate, CATEGORIES, MAX_POINTS


def zbirovi(league, tim, sezona):
    """Ukupni poeni tima po kolima jedne sezone."""
    return [sum(r["points"]) for ev in league["events"] if ev["season"] == sezona
            for r in ev["results"] if r["team"] == tim]


def test_isto_seme_isti_podaci():
    assert generate(2026) == generate(2026)


def test_svaki_tim_ima_6_rundi_u_opsegu():
    league, _ = generate()
    for ev in league["events"]:
        for r in ev["results"]:
            assert len(r["points"]) == len(CATEGORIES)
            assert all(0 <= p <= MAX_POINTS for p in r["points"])


def test_novajlija_ne_igra_prvu_sezonu():
    league, _ = generate()
    assert zbirovi(league, "T6", "S1") == []
    assert len(zbirovi(league, "T6", "S2")) == 8


def test_obrasci_postoje_u_podacima():
    league, _ = generate()
    zoki = zbirovi(league, "T2", "S2")
    assert sum(zoki[-3:]) / 3 > sum(zoki[:3]) / 3 + 5            # uspon
    maxbet = zbirovi(league, "T3", "S2")
    assert sum(maxbet[-3:]) / 3 < sum(maxbet[:5]) / 5 - 5        # pad forme
    cacak = zbirovi(league, "T5", "S2")
    assert cacak[4] == max(cacak) and cacak[4] > 35              # iznenađenje u 5. kolu
    sport = [r["points"][3] for ev in league["events"] for r in ev["results"] if r["team"] == "T4"]
    muzika = [r["points"][4] for ev in league["events"] for r in ev["results"] if r["team"] == "T4"]
    assert sum(sport) / len(sport) > sum(muzika) / len(muzika) + 5  # specijalista / slaba kategorija