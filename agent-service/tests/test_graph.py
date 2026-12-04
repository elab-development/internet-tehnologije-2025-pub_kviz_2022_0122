from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from agent_service.data_client import FileDataClient
from agent_service.graph import MAX_RETRIES, build_graph, resume_run, sqlite_checkpointer, start_run

TACNO = "# Kolo\nMaxbet je pobedio sa 46 poena."
POGRESNO = "# Kolo\nMaxbet je pobedio sa 99 poena."
TIM_OK = "Solidno veče za vaš tim."


class LazniModel:
    """Lažni model koji bira odgovor po SADRŽAJU poruka, a ne po redosledu poziva.
    Potrebno je jer se izveštaji timova pišu paralelno, pa redosled poziva nije unapred poznat."""

    def __init__(self, opsti=(TACNO,), tim=lambda tekst: TIM_OK, izmena="# Kolo (kraće)\nMaxbet 46."):
        self.opsti = list(opsti)        # redom: prva verzija, pa prepravke opšteg izveštaja
        self.tim = tim                  # funkcija: tekst poruke → izveštaj tima
        self.izmena = izmena            # odgovor na komentar urednika
        self.pozivi_tim = 0

    def invoke(self, poruke):
        sistem, ulaz = poruke[0].content, "\n".join(p.content for p in poruke[1:])
        if "Urednik je pročitao" in ulaz:
            return AIMessage(self.izmena)
        if "JEDAN tim" in sistem:
            self.pozivi_tim += 1
            return AIMessage(self.tim(ulaz))
        return AIMessage(self.opsti.pop(0) if len(self.opsti) > 1 else self.opsti[0])


def graf(model=None, checkpointer=None):
    return build_graph(FileDataClient(), model or LazniModel(), checkpointer or InMemorySaver())


# ---------- S6: paralelni izveštaji timova ----------
def test_svaki_tim_dobija_izvestaj():
    model = LazniModel()
    p = start_run(graf(model), "S2K5")
    assert set(p["team_reports"]) == {"T1", "T2", "T3", "T4", "T5", "T6"}
    assert model.pozivi_tim == 6
    assert p["waiting_for_review"]


def test_odsutan_tim_ne_dobija_izvestaj():
    p = start_run(graf(), "S2K2")
    assert "T4" not in p["team_reports"]


def test_greska_u_izvestaju_tima_se_prepravlja():
    def tim(ulaz):
        if "Team Priboj" in ulaz and "prethodni izveštaj" not in ulaz:
            return "Osvojili ste 99 poena."          # pogrešno samo u prvoj verziji za Priboj
        return TIM_OK
    p = start_run(graf(LazniModel(tim=tim)), "S2K5")
    assert p["retries"] == 1 and p["errors"] == {}
    assert "99" not in p["team_reports"]["T4"]


# ---------- S4: provera opšteg izveštaja ----------
def test_tacan_izvestaj_ide_na_pregled_bez_prepravke():
    p = start_run(graf(), "S2K5")
    assert p["status"] == "PENDING_REVIEW" and p["errors"] == {} and p["retries"] == 0


def test_pogresan_broj_vodi_u_prepravku():
    p = start_run(graf(LazniModel(opsti=[POGRESNO, TACNO])), "S2K5")
    assert p["retries"] == 1 and p["errors"] == {}
    assert "46" in p["general_report"]


def test_posle_max_pokusaja_odlucuje_covek():
    p = start_run(graf(LazniModel(opsti=[POGRESNO])), "S2K5")
    assert p["waiting_for_review"]
    assert p["retries"] == MAX_RETRIES and p["errors"] == {"general": ["99"]}


# ---------- S5: pauza i odluka organizatora ----------
def test_odobravanje_objavljuje():
    g = graf()
    start_run(g, "S2K5")
    p = resume_run(g, "S2K5", "odobri")
    assert p["status"] == "PUBLISHED" and not p["waiting_for_review"]


def test_izmena_sa_komentarom_pa_odobravanje():
    g = graf()
    start_run(g, "S2K5")
    p = resume_run(g, "S2K5", "izmeni", "skrati")
    assert p["waiting_for_review"] and "kraće" in p["general_report"]
    assert resume_run(g, "S2K5", "odobri")["status"] == "PUBLISHED"


def test_odbijanje():
    g = graf()
    start_run(g, "S2K5")
    assert resume_run(g, "S2K5", "odbij")["status"] == "REJECTED"


def test_stanje_prezivljava_restart(tmp_path):
    baza = tmp_path / "checkpoints.db"
    start_run(graf(checkpointer=sqlite_checkpointer(baza)), "S2K5")

    # "restart": nov graf, nova konekcija ka istom fajlu, nov model koji ništa ne zna
    novi = graf(LazniModel(opsti=["NE SME DA SE POZOVE"]), checkpointer=sqlite_checkpointer(baza))
    p = resume_run(novi, "S2K5", "odobri")
    assert p["status"] == "PUBLISHED" and "46" in p["general_report"] and len(p["team_reports"]) == 6
