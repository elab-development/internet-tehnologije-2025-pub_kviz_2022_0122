from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent_service.data_client import FileDataClient
from agent_service.graph import build_graph


def test_graf_prolazi_kroz_sva_tri_cvora():
    lazni_model = GenericFakeChatModel(messages=iter([AIMessage("# Izveštaj kola\nTekst.")]))
    graf = build_graph(FileDataClient(), lazni_model)

    rezultat = graf.invoke({"event_key": "S2K5"})

    assert rezultat["data"]["event"]["key"] == "S2K5"                 # load_data
    assert rezultat["metrics"]["event"]["winner"]                      # compute_metrics
    assert rezultat["general_report"].startswith("# Izveštaj kola")    # write_general_report
