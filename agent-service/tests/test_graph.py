from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent_service.data_client import FileDataClient
from agent_service.graph import MAX_RETRIES, build_graph


def lazni_model(*odgovori):
    """Lažni model koji redom vraća zadate tekstove — bez poziva Google-a."""
    return GenericFakeChatModel(messages=iter([AIMessage(o) for o in odgovori]))


def test_graf_prolazi_kroz_sve_cvorove():
    graf = build_graph(FileDataClient(), lazni_model("# Izveštaj kola\nPobednik je Maxbet sa 46 poena."))
    rezultat = graf.invoke({"event_key": "S2K5"})

    assert rezultat["data"]["event"]["key"] == "S2K5"     # load_data
    assert rezultat["metrics"]["event"]["winner"]          # compute_metrics
    assert rezultat["general_report"].startswith("#")     # write_general_report
    assert rezultat["errors"] == [] and rezultat["retries"] == 0   # check: sve tačno, bez prepravke


def test_pogresan_broj_vodi_u_prepravku():
    graf = build_graph(FileDataClient(), lazni_model(
        "# Kolo\nMaxbet je pobedio sa 99 poena.",        # 1. verzija: 99 ne postoji
        "# Kolo\nMaxbet je pobedio sa 46 poena.",        # prepravka: tačno
    ))
    rezultat = graf.invoke({"event_key": "S2K5"})

    assert rezultat["retries"] == 1
    assert rezultat["errors"] == []
    assert "46" in rezultat["general_report"]


def test_posle_max_pokusaja_graf_staje_i_ostavlja_greske():
    graf = build_graph(FileDataClient(), lazni_model(*["# Kolo\n99 poena."] * (MAX_RETRIES + 1)))
    rezultat = graf.invoke({"event_key": "S2K5"})

    assert rezultat["retries"] == MAX_RETRIES
    assert rezultat["errors"] == ["99"]
