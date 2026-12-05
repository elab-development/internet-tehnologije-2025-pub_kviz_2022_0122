from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from agent_service.data_client import FileDataClient
from agent_service.graph import MAX_RETRIES, MAX_TOOL_ROUNDS, build_graph, resume_run, sqlite_checkpointer, start_run

BROJ_99 = "broj 99 ne postoji u podacima"
from agent_service.schemas import Analiza, Uvid

TACNO = "# Kolo\nMaxbet premium partner evrolige je pobedio sa 46 poena."
POGRESNO = "# Kolo\nMaxbet premium partner evrolige je pobedio sa 99 poena."
TIM_OK = "Solidno veče za vaš tim."


class LazniModel:
    """Lažni model koji bira odgovor po SADRŽAJU poruka, a ne po redosledu poziva.
    Potrebno je jer se izveštaji timova pišu paralelno, pa redosled poziva nije unapred poznat."""

    def __init__(self, opsti=(TACNO,), tim=lambda tekst: TIM_OK, izmena="# Kolo (kraće)\nMaxbet premium partner evrolige, 46.",
                 alati=()):
        self.opsti = list(opsti)        # redom: prva verzija, pa prepravke opšteg izveštaja
        self.tim = tim                  # funkcija: tekst poruke → izveštaj tima
        self.izmena = izmena            # odgovor na komentar urednika
        self.alati = list(alati)        # redom: pozivi alata koje "analitičar" traži pre beleški
        self.pozivi_tim = 0

    # analitičar: bind_tools/with_structured_output kao kod pravog modela
    def bind_tools(self, tools):
        return self

    def with_structured_output(self, schema):
        lazni = self

        class Struktura:
            def invoke(self, poruke):
                lazni.beleske = poruke[-1].content
                return Analiza(uvidi=[Uvid(tim="Team Cacak", tip="SURPRISE_POS", vaznost=5,
                                           opis="Team Cacak je osvojio 44 poena.")])
        return Struktura()

    def invoke(self, poruke):
        sistem, ulaz = poruke[0].content, "\n".join(str(p.content) for p in poruke[1:])
        if "analitičar Srpske" in sistem:
            if self.alati:
                ime, args = self.alati.pop(0)
                return AIMessage("", tool_calls=[{"name": ime, "args": args, "id": f"poziv-{len(self.alati)}"}])
            return AIMessage("Beleške: Team Cacak — neočekivano dobar rezultat (44 poena).")
        if "Urednik je pročitao" in ulaz:
            return AIMessage(self.izmena)
        if "JEDAN tim" in sistem:
            self.pozivi_tim += 1
            return AIMessage(self.tim(ulaz))
        return AIMessage(self.opsti.pop(0) if len(self.opsti) > 1 else self.opsti[0])


def graf(model=None, checkpointer=None, **prekidaci):
    return build_graph(FileDataClient(), model or LazniModel(), checkpointer or InMemorySaver(), **prekidaci)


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
        if "Team Priboj" in ulaz and "Provera je našla" not in ulaz:
            return "Osvojili ste 99 poena."          # pogrešno samo u prvoj verziji za Priboj
        return TIM_OK
    p = start_run(graf(LazniModel(tim=tim)), "S2K5")
    assert p["stats"]["retries"] == 1 and p["errors"] == {}
    assert "99" not in p["team_reports"]["T4"]


# ---------- S4: provera opšteg izveštaja ----------
def test_tacan_izvestaj_ide_na_pregled_bez_prepravke():
    p = start_run(graf(), "S2K5")
    assert p["status"] == "PENDING_REVIEW" and p["errors"] == {} and p["stats"]["retries"] == 0


def test_pogresan_broj_vodi_u_prepravku():
    p = start_run(graf(LazniModel(opsti=[POGRESNO, TACNO])), "S2K5")
    assert p["stats"]["retries"] == 1 and p["errors"] == {}
    assert p["stats"]["issue_log"] == [1, 0]                 # 1 problem, pa posle prepravke 0
    assert "46" in p["general_report"]


def test_posle_max_pokusaja_odlucuje_covek():
    p = start_run(graf(LazniModel(opsti=[POGRESNO])), "S2K5")
    assert p["waiting_for_review"]
    assert p["stats"]["retries"] == MAX_RETRIES and p["errors"] == {"general": [BROJ_99]}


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


# ---------- S7: analitičar sa alatima i structured output ----------
def test_analiticar_bez_alata_daje_uvide():
    p = start_run(graf(), "S2K5")
    assert p["stats"]["tool_calls"] == []
    assert p["insights"][0]["tim"] == "Team Cacak" and p["insights"][0]["tip"] == "SURPRISE_POS"


def test_analiticar_sam_poziva_alat():
    model = LazniModel(alati=[("get_team_history", {"team_name": "Team Cacak"})])
    g = graf(model)
    p = start_run(g, "S2K5")
    assert p["stats"]["tool_calls"] == ["get_team_history"]
    poruke = g.get_state({"configurable": {"thread_id": "S2K5"}}).values["messages"]
    assert any(m.type == "tool" and "prethodna_sezona_prosek" in m.content for m in poruke)


def test_broj_krugova_alata_je_ogranicen():
    model = LazniModel(alati=[("get_category_ranking", {"category": "Sport"})] * 10)
    p = start_run(graf(model), "S2K5")
    assert len(p["stats"]["tool_calls"]) == MAX_TOOL_ROUNDS + 1       # 4. zahtev se više ne izvršava
    assert p["insights"]                                     # graf je ipak nastavio dalje


def test_uvidi_stizu_do_izvestaja_tima():
    vidjeno = []
    def tim(ulaz):
        vidjeno.append(ulaz)
        return TIM_OK
    start_run(graf(LazniModel(tim=tim)), "S2K5")
    assert any("Team Cacak" in v and "Uvidi analitičara" in v for v in vidjeno)


# ---------- dodaci iz referentnog rešenja ----------
def test_opsti_izvestaj_mora_da_pomene_pobednika():
    bez_pobednika = "# Kolo\nLepo veče u Sky Caffe."
    p = start_run(graf(LazniModel(opsti=[bez_pobednika, TACNO])), "S2K5")
    assert p["stats"]["retries"] == 1 and p["errors"] == {}


def test_rezervni_put_za_uvide():
    class BezStrukture(LazniModel):
        def with_structured_output(self, schema):
            class Pada:
                def invoke(self, poruke):
                    raise ValueError("model nije vratio ispravan JSON")
            return Pada()
    p = start_run(graf(BezStrukture()), "S2K5")
    assert p["stats"]["insights_source"] == "fallback"
    assert any(u["tim"] == "Team Cacak" and u["tip"] == "SURPRISE_POS" for u in p["insights"])


def test_merenje_vremena_po_cvoru():
    cvorovi = {t["node"] for t in start_run(graf(), "S2K5")["stats"]["timings"]}
    assert {"load_data", "compute_metrics", "analyst_agent", "write_team_report", "check"} <= cvorovi


def test_bez_coveka_odmah_objavljuje():
    p = start_run(graf(with_review=False), "S2K5")
    assert p["status"] == "PUBLISHED" and not p["waiting_for_review"]


def test_bez_provere_nema_prepravke():
    p = start_run(graf(LazniModel(opsti=[POGRESNO]), with_fact_check=False, with_review=False), "S2K5")
    assert "99" in p["general_report"] and p["stats"]["retries"] == 0 and p["stats"]["issue_log"] == []


def test_sekvencijalno_daje_iste_izvestaje():
    p = start_run(graf(parallel=False), "S2K5")
    assert set(p["team_reports"]) == {"T1", "T2", "T3", "T4", "T5", "T6"}
    assert "write_team_reports_seq" in {t["node"] for t in p["stats"]["timings"]}
