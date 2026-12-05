from agent_service.data_client import FileDataClient
from agent_service.tools import make_tools

client = FileDataClient()
alati = {t.name: t for t in make_tools(client, client.get_event_data("S2K5"))}


def test_istorija_tima_ima_ovu_i_proslu_sezonu():
    h = alati["get_team_history"].invoke({"team_name": "Zoki i ekipa"})
    assert [x["kolo"] for x in h["ova_sezona"]] == ["S2K1", "S2K2", "S2K3", "S2K4", "S2K5"]
    assert h["prethodna_sezona_kola"] == 8 and h["prethodna_sezona_prosek"] > 30


def test_novajlija_nema_proslu_sezonu():
    assert alati["get_team_history"].invoke({"team_name": "Kviz Majstori"})["prethodna_sezona_prosek"] is None


def test_rang_po_kategoriji():
    rang = alati["get_category_ranking"].invoke({"category": "Sport"})
    assert rang[0]["tim"] == "Team Priboj"


def test_pogresan_unos_vraca_poruku_umesto_greske():
    assert "greska" in alati["get_team_history"].invoke({"team_name": "Nepostojeći"})
    assert "greska" in alati["get_category_ranking"].invoke({"category": "Hemija"})[0]
