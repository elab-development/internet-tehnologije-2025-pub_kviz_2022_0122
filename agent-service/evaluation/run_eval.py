"""Evaluacija agenta.

    uv run python -m evaluation.run_eval e0
    uv run python -m evaluation.run_eval e1 e3 e4 [--fake]
    uv run python -m evaluation.summarize

E0  oznake metrika naspram ground truth-a
E1  tačnost brojeva sa proverom i bez nje
E2  uvidi modela naspram ground truth-a (iz pokretanja E1)
E3  konzistentnost: isto kolo pet puta
E4  paralelno naspram sekvencijalnog pisanja izveštaja

Pokretanja se upisuju u results/runs.jsonl; prekinuta evaluacija se nastavlja istom komandom.
"""

import argparse
import json
import time
from pathlib import Path

from langchain_core.callbacks import BaseCallbackHandler
from langgraph.checkpoint.memory import InMemorySaver

from agent_service.data_client import FileDataClient
from agent_service.fact_check import extract_numbers
from agent_service.graph import build_graph, find_problems, start_run
from agent_service.llm import FakeQuizModel, get_model
from agent_service.metrics import compute_metrics

from .common import TIPOVI, ocekivano, ucitaj

E1_KOLA = ["S1K4", "S1K5", "S1K6", "S1K7", "S1K8", "S2K4", "S2K5", "S2K6", "S2K7", "S2K8"]
E3_KOLO, E3_PONAVLJANJA = "S2K6", 5
E4_KOLA = ["S2K4", "S2K5", "S2K6", "S2K7", "S2K8"]
REZULTATI = Path(__file__).parent


class BrojacTokena(BaseCallbackHandler):
    """Broji pozive modela i tokene tokom jednog pokretanja grafa."""

    def __init__(self):
        self.pozivi = self.ulaz = self.izlaz = 0

    def on_llm_end(self, response, **kwargs):
        self.pozivi += 1
        for gen in response.generations:
            for g in gen:
                u = getattr(getattr(g, "message", None), "usage_metadata", None) or {}
                self.ulaz += u.get("input_tokens", 0)
                self.izlaz += u.get("output_tokens", 0)


def jedno_pokretanje(client, model, kolo: str, *, provera: bool, paralelno: bool) -> dict:
    """Jedno pokretanje grafa bez ljudskog pregleda."""
    graf = build_graph(client, model, InMemorySaver(),
                       with_fact_check=provera, parallel=paralelno, with_review=False)
    brojac = BrojacTokena()
    pocetak = time.perf_counter()
    p = start_run(graf, kolo, thread_id=f"eval-{kolo}", callbacks=[brojac])
    sekundi = time.perf_counter() - pocetak

    # isto pravilo kao u grafu, i kada je provera u grafu isključena
    problemi = find_problems(p["metrics"], p["insights"], p["general_report"], p["team_reports"], p["tool_results"])
    nepotkrepljeni = sum(1 for lista in problemi.values() for x in lista if x.startswith("broj "))
    ukupno = len(extract_numbers(p["general_report"])) + sum(len(extract_numbers(t)) for t in p["team_reports"].values())
    return {
        "kolo": kolo,
        "status": p["status"],
        "sekundi": round(sekundi, 2),
        "pozivi_modela": brojac.pozivi,
        "ulazni_tokeni": brojac.ulaz,
        "izlazni_tokeni": brojac.izlaz,
        "brojeva_ukupno": ukupno,
        "brojeva_nepotkrepljeno": nepotkrepljeni,
        "pobednik_nedostaje": any("pobednik" in x for x in problemi.get("general", [])),
        "stats": p["stats"],
        "uvidi": [{"tim": u["tim"], "tip": u["tip"]} for u in p["insights"]],
        "opsti_izvestaj": p["general_report"],
    }


class Zapisnik:
    """Upisuje pokretanja u runs.jsonl i preskače već urađena."""

    def __init__(self, putanja: Path):
        self.putanja = putanja
        putanja.parent.mkdir(parents=True, exist_ok=True)
        self.urađeno = set()
        if putanja.exists():
            self.urađeno = {json.loads(l)["id"] for l in putanja.read_text(encoding="utf-8").splitlines() if l.strip()}

    def pokreni(self, id_: str, fn, pauza: float):
        if id_ in self.urađeno:
            print(f"  preskačem {id_} (već urađeno)")
            return
        print(f"  {id_} ...", end=" ", flush=True)
        zapis = {"id": id_, **fn()}
        with self.putanja.open("a", encoding="utf-8") as f:
            f.write(json.dumps(zapis, ensure_ascii=False) + "\n")
        self.urađeno.add(id_)
        print(f"{zapis['sekundi']} s, {zapis['pozivi_modela']} poziva, "
              f"nepotkrepljenih brojeva: {zapis['brojeva_nepotkrepljeno']}")
        time.sleep(pauza)


def e0(izlaz: Path) -> None:
    """Oznake iz compute_metrics naspram ground truth-a za svih 16 kola."""
    league, gt = ucitaj()
    client = FileDataClient()
    po_tipu = {t: {"tacno": 0, "lazno_pozitivno": 0, "propusteno": 0} for t in TIPOVI}
    greske = []
    for ev in league["events"]:
        m = compute_metrics(client.get_event_data(ev["key"]))
        nadjeno = {(t, f) for t, v in m["teams"].items() for f in v["flags"]}
        exp = ocekivano(gt, ev)
        for _, tip in nadjeno & exp:
            po_tipu[tip]["tacno"] += 1
        for tim, tip in nadjeno - exp:
            po_tipu[tip]["lazno_pozitivno"] += 1
            greske.append({"kolo": ev["key"], "tim": tim, "tip": tip, "greska": "lažno pozitivno"})
        for tim, tip in exp - nadjeno:
            po_tipu[tip]["propusteno"] += 1
            greske.append({"kolo": ev["key"], "tim": tim, "tip": tip, "greska": "propušteno"})
    (izlaz / "e0.json").write_text(json.dumps({"po_tipu": po_tipu, "greske": greske}, ensure_ascii=False, indent=1),
                                   encoding="utf-8")
    tp, fp, fn = (sum(v[k] for v in po_tipu.values()) for k in ("tacno", "lazno_pozitivno", "propusteno"))
    print(f"E0: tačnih {tp}, lažno pozitivnih {fp}, propuštenih {fn} → "
          f"preciznost {tp / (tp + fp):.2f}, odziv {tp / (tp + fn):.2f}  (detalji u {izlaz / 'e0.json'})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("eksperimenti", nargs="+", choices=["e0", "e1", "e3", "e4"])
    parser.add_argument("--fake", action="store_true", help="lažni model — samo proba skripte")
    parser.add_argument("--pauza", type=float, default=None, help="sekundi između pokretanja (podrazumevano 30)")
    args = parser.parse_args()

    izlaz = REZULTATI / ("results-fake" if args.fake else "results")
    izlaz.mkdir(exist_ok=True)
    if "e0" in args.eksperimenti:
        e0(izlaz)
    if set(args.eksperimenti) == {"e0"}:
        return

    client = FileDataClient()
    model = FakeQuizModel() if args.fake else get_model()
    pauza = args.pauza if args.pauza is not None else (0 if args.fake else 30)
    z = Zapisnik(izlaz / "runs.jsonl")

    if "e1" in args.eksperimenti:
        print("E1: tačnost sa i bez provere")
        for k in E1_KOLA:
            z.pokreni(f"e1/{k}/sa_proverom", lambda k=k: {"eksperiment": "e1", "varijanta": "sa_proverom",
                      **jedno_pokretanje(client, model, k, provera=True, paralelno=True)}, pauza)
            z.pokreni(f"e1/{k}/bez_provere", lambda k=k: {"eksperiment": "e1", "varijanta": "bez_provere",
                      **jedno_pokretanje(client, model, k, provera=False, paralelno=True)}, pauza)
    if "e3" in args.eksperimenti:
        print("E3: konzistentnost (isto kolo više puta)")
        for i in range(1, E3_PONAVLJANJA + 1):
            z.pokreni(f"e3/{E3_KOLO}/{i}", lambda: {"eksperiment": "e3", "varijanta": "ponavljanje",
                      **jedno_pokretanje(client, model, E3_KOLO, provera=True, paralelno=True)}, pauza)
    if "e4" in args.eksperimenti:
        print("E4: sekvencijalno pisanje (paralelna pokretanja su iz E1)")
        for k in E4_KOLA:
            z.pokreni(f"e4/{k}/sekvencijalno", lambda k=k: {"eksperiment": "e4", "varijanta": "sekvencijalno",
                      **jedno_pokretanje(client, model, k, provera=True, paralelno=False)}, pauza)
    print("Gotovo. Sledeće: uv run python -m evaluation.summarize" + (" --fake" if args.fake else ""))


if __name__ == "__main__":
    main()
