# agent-service

Python servis koji posle svakog kola analizira rezultate Pub Kviz lige, piše opšti izveštaj i izveštaje za timove i, nakon odobrenja organizatora, objavljuje ih u aplikaciji. Tok rada je implementiran kao LangGraph graf, a servis sa Next.js aplikacijom komunicira isključivo preko njenog API-ja.

## Pokretanje

```bash
uv sync
cp .env.example .env              # upisati GOOGLE_API_KEY i SERVICE_KEY
uv run uvicorn agent_service.api:app --port 8000
```

Besplatan ključ se pravi na [aistudio.google.com/apikey](https://aistudio.google.com/apikey) (**Create API key**). Isti `SERVICE_KEY` mora biti postavljen kao `AGENT_SERVICE_KEY` u `.env` fajlu aplikacije, a `AGENT_SERVICE_URL` u aplikaciji pokazuje na ovaj servis.

## Promenljive okruženja

| Promenljiva | Opis |
|---|---|
| `GOOGLE_API_KEY` | ključ za Gemini API |
| `AGENT_LLM` | `real` (Gemini) ili `fake` (lažni model, bez API ključa) |
| `DATA_SOURCE` | `http` (interni API aplikacije) ili `file` (`fixtures/league.json`) |
| `APP_BASE_URL` | adresa Next.js aplikacije |
| `SERVICE_KEY` | zajednički ključ za interne rute aplikacije |
| `AGENT_MODEL` | opciono, podrazumevano `google_genai:gemini-3.5-flash-lite` |

## API

| Metoda | Putanja | Opis |
|---|---|---|
| `POST` | `/runs` | pokreće analizu kola (`{"event_id": 12}`) i vraća nacrt za pregled |
| `POST` | `/runs/{thread_id}/resume` | odluka organizatora: `approve`, `revise` (uz komentar) ili `reject` |
| `GET` | `/runs/{thread_id}` | trenutno stanje izvršavanja |
| `GET` | `/health` | provera rada servisa |

## Struktura

```
src/agent_service/
├── api.py          FastAPI rute
├── graph.py        LangGraph graf (stanje, čvorovi, ivice)
├── metrics.py      deterministički proračun metrika i obrazaca
├── tools.py        alati analitičara
├── fact_check.py   provera brojeva u izveštajima
├── data_client.py  izvori podataka (HTTP i fajl)
├── prompts.py      uputstva za model
├── schemas.py      šeme za strukturisani izlaz
├── views.py        tekstualni prikaz metrika za model
├── llm.py          konfiguracija modela
├── config.py       podešavanja iz okruženja
├── generator.py    generator sintetičkih podataka lige
└── cli.py          pokretanje iz terminala
evaluation/         evaluacija (E0–E4) i rezultati
fixtures/           sintetički podaci i ground truth
tests/              testovi (pytest, sa lažnim modelom)
```

## Testovi i evaluacija

```bash
uv run pytest
uv run python -m evaluation.run_eval e0
uv run python -m evaluation.run_eval e1 e3 e4
uv run python -m evaluation.summarize
```

Testovi ne koriste pravi model ni mrežu. Rezultati evaluacije nalaze se u `evaluation/results/summary.md`.
