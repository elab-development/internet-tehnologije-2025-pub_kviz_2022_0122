from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from agent_service.data_client import FileDataClient
from agent_service.graph import MAX_RETRIES, build_graph, resume_run, sqlite_checkpointer, start_run

TACNO = "# Kolo\nMaxbet je pobedio sa 46 poena."
POGRESNO = "# Kolo\nMaxbet je pobedio sa 99 poena."


def lazni_model(*odgovori):
    """Lažni model koji redom vraća zadate tekstove — bez poziva Google-a."""
    return GenericFakeChatModel(messages=iter([AIMessage(o) for o in odgovori]))


def graf(*odgovori, checkpointer=None):
    return build_graph(FileDataClient(), lazni_model(*odgovori), checkpointer or InMemorySaver())


# ---------- S3/S4: generisanje i provera ----------
def test_tacan_izvestaj_ide_na_pregled_bez_prepravke():
    p = start_run(graf(TACNO), "S2K5")
    assert p["waiting_for_review"] and p["status"] == "PENDING_REVIEW"
    assert p["errors"] == [] and p["retries"] == 0


def test_pogresan_broj_vodi_u_prepravku():
    p = start_run(graf(POGRESNO, TACNO), "S2K5")
    assert p["retries"] == 1 and p["errors"] == []
    assert "46" in p["general_report"]


def test_posle_max_pokusaja_odlucuje_covek():
    p = start_run(graf(*[POGRESNO] * (MAX_RETRIES + 1)), "S2K5")
    assert p["waiting_for_review"]
    assert p["retries"] == MAX_RETRIES and p["errors"] == ["99"]


# ---------- S5: pauza i odluka organizatora ----------
def test_odobravanje_objavljuje():
    g = graf(TACNO)
    start_run(g, "S2K5")
    p = resume_run(g, "S2K5", "odobri")
    assert p["status"] == "PUBLISHED" and not p["waiting_for_review"]


def test_izmena_sa_komentarom_pa_odobravanje():
    g = graf(TACNO, "# Kolo (kraće)\nMaxbet 46.")
    start_run(g, "S2K5")
    p = resume_run(g, "S2K5", "izmeni", "skrati")
    assert p["waiting_for_review"] and "kraće" in p["general_report"]
    assert resume_run(g, "S2K5", "odobri")["status"] == "PUBLISHED"


def test_odbijanje():
    g = graf(TACNO)
    start_run(g, "S2K5")
    assert resume_run(g, "S2K5", "odbij")["status"] == "REJECTED"


def test_stanje_prezivljava_restart(tmp_path):
    baza = tmp_path / "checkpoints.db"
    start_run(graf(TACNO, checkpointer=sqlite_checkpointer(baza)), "S2K5")

    # "restart": nov graf, nova konekcija ka istom fajlu, nov model koji ništa ne zna
    novi = graf(checkpointer=sqlite_checkpointer(baza))
    p = resume_run(novi, "S2K5", "odobri")
    assert p["status"] == "PUBLISHED" and "46" in p["general_report"]
