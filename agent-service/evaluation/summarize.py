"""Tabele za poglavlje 5 iz sačuvanih pokretanja (results/runs.jsonl i results/e0.json).

    uv run python -m evaluation.summarize          # → results/summary.md
    uv run python -m evaluation.summarize --fake   # → results-fake/summary.md
"""

import json
import sys
from statistics import mean, median

from .common import TIPOVI, ocekivano, prosecni_jaccard, ucitaj
from .run_eval import E4_KOLA, REZULTATI


def r(x, n=1):
    return round(x, n)


def main() -> None:
    izlaz = REZULTATI / ("results-fake" if "--fake" in sys.argv else "results")
    league, gt = ucitaj()
    kola = {e["key"]: e for e in league["events"]}
    ime_u_kljuc = {t["name"]: t["key"] for t in league["teams"]}
    runs = [json.loads(l) for l in (izlaz / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] \
        if (izlaz / "runs.jsonl").exists() else []
    md = ["# Rezultati evaluacije", ""]

    # ---------- E0 ----------
    if (izlaz / "e0.json").exists():
        e0 = json.loads((izlaz / "e0.json").read_text(encoding="utf-8"))["po_tipu"]
        md += ["## E0 — deterministički sloj (oznake metrika naspram ground truth-a)", "",
               "| Obrazac | Tačno | Lažno pozitivno | Propušteno |", "|---|---|---|---|"]
        for t in TIPOVI:
            v = e0[t]
            md.append(f"| {t} | {v['tacno']} | {v['lazno_pozitivno']} | {v['propusteno']} |")
        tp, fp, fn = (sum(v[k] for v in e0.values()) for k in ("tacno", "lazno_pozitivno", "propusteno"))
        md += ["", f"Preciznost {tp / (tp + fp):.2f}, odziv {tp / (tp + fn):.2f}.", ""]

    def grupa(eksp, var):
        return [x for x in runs if x["eksperiment"] == eksp and x["varijanta"] == var]

    # ---------- E1 ----------
    md += ["## E1 — tačnost brojeva u izveštajima", "",
           "| Varijanta | Pokretanja | Brojeva | Nepotkrepljenih | Tačnost | Pokretanja sa prepravkom | Prosečno s | Poziva modela | Ulaznih tokena | Izlaznih tokena |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for var in ("sa_proverom", "bez_provere"):
        g = grupa("e1", var)
        if not g:
            continue
        uk = sum(x["brojeva_ukupno"] for x in g)
        nep = sum(x["brojeva_nepotkrepljeno"] for x in g)
        sa_prep = sum(1 for x in g if x["stats"]["retries"] > 0)
        md.append(f"| {var} | {len(g)} | {uk} | {nep} | {100 * (uk - nep) / uk if uk else 100:.1f}% | {sa_prep} | "
                  f"{r(mean(x['sekundi'] for x in g))} | {r(mean(x['pozivi_modela'] for x in g))} | "
                  f"{round(mean(x['ulazni_tokeni'] for x in g))} | {round(mean(x['izlazni_tokeni'] for x in g))} |")
    md.append("")

    # ---------- E2 ----------
    e1_sve = grupa("e1", "sa_proverom") + grupa("e1", "bez_provere")
    if e1_sve:
        pogodjeno = uvida = ocek = 0
        izvori = {"llm": 0, "fallback": 0}
        for x in e1_sve:
            nadjeno = {(ime_u_kljuc.get(u["tim"]), u["tip"]) for u in x["uvidi"] if u["tip"] in TIPOVI}
            exp = ocekivano(gt, kola[x["kolo"]])
            pogodjeno += len(nadjeno & exp)
            uvida += len(nadjeno)
            ocek += len(exp)
            izvori[x["stats"]["insights_source"]] = izvori.get(x["stats"]["insights_source"], 0) + 1
        alati = sum(len(x["stats"]["tool_calls"]) for x in e1_sve)
        md += ["## E2 — uvidi modela naspram ground truth-a (iz pokretanja E1)", "",
               f"- preciznost uvida: {pogodjeno}/{uvida} = {pogodjeno / uvida:.2f}" if uvida else "- nema uvida",
               f"- odziv (pronađeni ugrađeni obrasci): {pogodjeno}/{ocek} = {pogodjeno / ocek:.2f}" if ocek else "",
               f"- izvor uvida: model {izvori.get('llm', 0)}, rezervni put {izvori.get('fallback', 0)}",
               f"- pozivi alata analitičara: {alati} u {len(e1_sve)} pokretanja", ""]

    # ---------- E3 ----------
    e3 = grupa("e3", "ponavljanje")
    if e3:
        skupovi = [{(u["tim"], u["tip"]) for u in x["uvidi"]} for x in e3]
        u_svima = set.intersection(*skupovi)
        md += ["## E3 — konzistentnost (isto kolo više puta)", "",
               f"- pokretanja: {len(e3)} (kolo {e3[0]['kolo']})",
               f"- prosečno poklapanje uvida (Žakarov indeks): {prosecni_jaccard(skupovi)}",
               f"- uvidi prisutni u SVIM ponavljanjima: {sorted(u_svima)}", ""]

    # ---------- E4 ----------
    par = {x["kolo"]: x for x in grupa("e1", "sa_proverom") if x["kolo"] in E4_KOLA}
    sek = {x["kolo"]: x for x in grupa("e4", "sekvencijalno")}
    zajednicka = sorted(set(par) & set(sek))
    if zajednicka:
        md += ["## E4 — paralelno naspram sekvencijalnog pisanja", "",
               "| Kolo | Paralelno s | Sekvencijalno s |", "|---|---|---|"]
        for k in zajednicka:
            md.append(f"| {k} | {par[k]['sekundi']} | {sek[k]['sekundi']} |")
        mp, ms = median(par[k]["sekundi"] for k in zajednicka), median(sek[k]["sekundi"] for k in zajednicka)
        md += ["", f"Medijana: paralelno {mp:.1f} s, sekvencijalno {ms:.1f} s.", ""]

    (izlaz / "summary.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    print(f"\n→ {izlaz / 'summary.md'}")


if __name__ == "__main__":
    main()
