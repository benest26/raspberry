# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This repository contains two independent Python projects:

1. **Newsletter Pipeline** (root) — Automated scheduler that generates and distributes a French AI newsletter (*L'IA Pratique*) using Claude, Google Sheets, Brevo SMTP, Buffer, and Beehiiv.
2. **Pokéball Backend** (`pokeball-backend/`) — FastAPI microservice for storing and serving reusable AI agent personas as Markdown files.

---

## Newsletter Pipeline

### Setup & Run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # fill in credentials

python main.py --run-now   # run pipeline immediately
python main.py             # start scheduler (Monday 07:00 CET)
```

Logs go to both stdout and `newsletter_pipeline.log`.

### Required env vars

See `.env.example`. Key variables:
- `ANTHROPIC_API_KEY` — Claude API
- `GOOGLE_CREDENTIALS_FILE` / `GOOGLE_SHEET_ID` — Google Sheets source
- `BREVO_SMTP_LOGIN` / `BREVO_SMTP_KEY` — email sending
- `BUFFER_ACCESS_TOKEN` — social publishing
- `BEEHIIV_API_KEY` / `BEEHIIV_PUBLICATION_ID` — newsletter platform

### Architecture

**Data flow:** `sheets_client.fetch_articles()` → `newsletter_generator.generate_newsletter()` → saved back to Sheets → parallel dispatch to email, Buffer, Beehiiv.

**`main.py`** — 6-step orchestration pipeline. Steps 3–6 are non-blocking (errors are logged but don't halt subsequent steps). Accepts `--run-now` CLI flag.

**`newsletter_generator.py`** — Two Claude calls:
- `generate_newsletter(articles)` uses the *Clara Fontaine* persona (`CLARA_SYSTEM_PROMPT`), returns a formatted newsletter string (max 1500 tokens).
- `generate_social_posts(newsletter)` returns 5 posts separated by `---POST_SEPARATOR---` (max 2000 tokens). Uses `claude-sonnet-4-6`.

**`social_publisher.py`** — Auto-discovers Buffer profiles via the API; routes posts 0, 2, 4 → Twitter/X and posts 1, 3 → LinkedIn. Includes exponential backoff retry.

**`sheets_client.py`** — Reads article data from a configured Google Sheet; also writes the generated newsletter back for record-keeping.

---

## Pokéball Backend

### Setup & Run

```bash
cd pokeball-backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

uvicorn main:app --reload --port 8000   # local dev
```

### Run tests

```bash
cd pokeball-backend
pytest tests/test_api.py -v             # all tests
pytest tests/test_api.py -v -k "test_name"  # single test
```

### Docker

```bash
docker build -t pokeball-backend .
docker run -p 8000:8000 -e API_TOKEN=your_token pokeball-backend
```

### Required env vars

- `API_TOKEN` — Bearer token for all authenticated endpoints (auto-generated if absent)
- `POKEBALLS_DIR` — directory for Markdown storage (default: `./pokeballs`)

### Architecture

Pokéballs are **Markdown files on disk**, one per agent persona. The filename is derived from the agent's name via slugification (UTF-8 → ASCII safe).

**Authentication:** All routes require `Authorization: Bearer <token>` via `secrets.compare_digest`, except `GET /pokeballs/{nom}/public` which is unauthenticated for LLM consumption.

**Fixed Markdown structure** — every Pokéball has 6 sections:
1. Identité
2. Mission
3. Protocole
4. Logique de décision
5. Format de sortie
6. Expériences capitalisées

The `POST /pokeballs/{nom}/cases` endpoint appends a timestamped case entry to section 6 using regex-based section parsing.

**Key endpoints:**
- `POST /pokeballs` — create new pokéball
- `GET /pokeballs/{nom}` — read (authenticated)
- `GET /pokeballs/{nom}/public` — read (public, for agent use)
- `PATCH /pokeballs/{nom}` — update fields
- `DELETE /pokeballs/{nom}` — delete
- `POST /pokeballs/{nom}/cases` — append a case to experiences section
