from agent_service.data_client import FileDataClient
from agent_service.metrics import compute_metrics, slope

client = FileDataClient()


def oznake(kolo, tim):
    return compute_metrics(client.get_event_data(kolo))["teams"][tim]["flags"]


def test_trend():
    assert slope([30, 32, 34, 36]) == 2
    assert slope([40, 40, 40]) == 0
    assert slope([30, 31, 32, 60, 34]) == 1      # jedno ekstremno kolo ne kvari trend


def test_rang_i_zbir():
    m = compute_metrics(client.get_event_data("S2K5"))
    rangovi = sorted(t["rank"] for t in m["teams"].values())
    assert rangovi == list(range(1, len(rangovi) + 1))
    for t in m["teams"].values():
        assert t["points"] == sum(t["rounds"].values())


def test_odsutan_tim_nije_u_kolu():
    assert "T4" not in compute_metrics(client.get_event_data("S2K2"))["teams"]


def test_ugradjeni_obrasci_su_prepoznati():
    assert "RISING" in oznake("S2K8", "T2")
    assert "FORM_DROP" in oznake("S2K8", "T3")
    assert "SURPRISE_POS" in oznake("S2K5", "T5")
    assert "SPECIALIST" in oznake("S2K8", "T4")
    assert "WEAK_CATEGORY" in oznake("S2K8", "T4")
    assert "NEWCOMER" in oznake("S2K1", "T6")


def test_stabilan_tim_nema_oznaka():
    assert oznake("S2K8", "T1") == []