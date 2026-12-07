from agent_service.fact_check import fact_check

IZVOR = "3. Team Cacak: 44 poena (+18.25 u odnosu na prosek sezone 25.75); trend -1.25 poena po kolu"


def test_tacni_brojevi_prolaze():
    assert fact_check("Team Cacak je osvojio 44 poena, 18,25 iznad proseka od 25.75.", IZVOR) == []


def test_zaokruzivanje_i_apsolutna_vrednost_su_dozvoljeni():
    assert fact_check("Prosek je bio oko 26 (tačnije 25,8), a trend pada 1,25 poena.", IZVOR) == []


def test_izmisljen_broj_je_greska():
    assert fact_check("Team Cacak je osvojio 47 poena.", IZVOR) == ["47"]


def test_datumi_se_ne_proveravaju():
    assert fact_check("Kolo je odigrano 2026-08-29, odnosno 29.08.2026.", IZVOR) == []


def test_broj_iz_rezultata_alata_je_dozvoljen():
    alat = '{"prethodna_sezona_prosek": 27.13}'
    assert fact_check("Prošle sezone prosek je bio 27,13.", IZVOR) == ["27.13"]
    assert fact_check("Prošle sezone prosek je bio 27,13.", IZVOR, alat) == []
