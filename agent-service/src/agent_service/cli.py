"""Pokretanje agenta iz terminala (isti tok koji će kasnije pokretati FastAPI).

  uv run python -m agent_service.cli start S2K5
  uv run python -m agent_service.cli nastavi S2K5 izmeni "skrati na 100 reči"
  uv run python -m agent_service.cli nastavi S2K5 odobri
  uv run python -m agent_service.cli nastavi S2K5 odbij
  uv run python -m agent_service.cli ponovi S2K5        # posle greške (npr. 503)
  uv run python -m agent_service.cli stanje S2K5
"""

import sys

from .data_client import FileDataClient
from .graph import build_graph, resume_run, retry_run, run_payload, sqlite_checkpointer, start_run
from .llm import get_model


def ispisi(p: dict) -> None:
    st = p["stats"]
    print(f"Alati koje je analitičar pozvao: {st['tool_calls'] or 'nijedan'}")
    print(f"Uvidi ({st['insights_source']}):")
    for u in p["insights"]:
        print(f"  [{u['vaznost']}] {u['tim']} – {u['tip']}: {u['opis']}")
    print()
    print(p["general_report"] or "(još nema izveštaja)")
    for tim, tekst in p["team_reports"].items():
        print(f"\n### Izveštaj za tim {tim}\n{tekst}")
    ukupno = sum(t["seconds"] for t in st["timings"])
    print(f"\n--- {p['event_key']} | status: {p['status']} | prepravki: {st['retries']}"
          f" | problemi po krugu provere: {st['issue_log']} | zbir trajanja čvorova {ukupno:.1f} s")
    if p["errors"]:
        print(f"Preostali problemi: {p['errors']}")
    if p["waiting_for_review"]:
        print("⏸  Čeka odluku:  nastavi <kolo> odobri | izmeni \"komentar\" | odbij")


def main() -> None:
    komanda, kolo = sys.argv[1], sys.argv[2]
    graf = build_graph(FileDataClient(), get_model(), sqlite_checkpointer())

    if komanda == "start":
        ispisi(start_run(graf, kolo))
    elif komanda == "nastavi":
        akcija = sys.argv[3]
        komentar = sys.argv[4] if len(sys.argv) > 4 else ""
        ispisi(resume_run(graf, kolo, akcija, komentar))
    elif komanda == "ponovi":
        ispisi(retry_run(graf, kolo))
    elif komanda == "stanje":
        ispisi(run_payload(graf, kolo))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
