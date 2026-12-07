import httpx

from agent_service.data_client import FileDataClient, HttpDataClient
from agent_service.metrics import compute_metrics


def http_klijent(transport):
    k = HttpDataClient("http://app", "tajna")
    k.http = httpx.Client(base_url="http://app", headers={"x-service-key": "tajna"}, transport=transport)
    return k


def test_http_i_fajl_daju_iste_metrike(lazna_aplikacija):
    """S2K5 (id 13) preko HTTP-a i iz fajla daje iste metrike."""
    transport, _ = lazna_aplikacija
    iz_fajla = compute_metrics(FileDataClient().get_event_data("S2K5"))
    preko_http = compute_metrics(http_klijent(transport).get_event_data("13"))

    po_imenu = lambda m: {t["name"]: (t["points"], t["rank"], t["trend"], t["flags"]) for t in m["teams"].values()}
    assert po_imenu(iz_fajla) == po_imenu(preko_http)


def test_http_istorija_tima(lazna_aplikacija):
    transport, _ = lazna_aplikacija
    h = http_klijent(transport).get_team_history("2", "13")
    assert [x["event"] for x in h["current_season"]] == ["9", "10", "11", "12", "13"]
    assert len(h["previous_season"]) == 8


def test_objava_salje_izvestaje_aplikaciji(lazna_aplikacija):
    transport, objavljeno = lazna_aplikacija
    http_klijent(transport).publish_reports("13", "event-13-x", "# Kolo", {"4": "Tekst za tim 4"})
    assert objavljeno == [{"thread_id": "event-13-x", "general_report": "# Kolo",
                           "team_reports": [{"team_id": 4, "content": "Tekst za tim 4"}]}]
