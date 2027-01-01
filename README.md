# Scout — Autonomous AI Web Testing Agent

Scout is a helper that visits a website like a person would and looks for things that may be broken or hard to use. You give it a public website address. Scout explores the site, checks accessibility, saves screenshots of possible issues, and explains what it found in a report.

You do not need to write test scripts. Scout is an early-stage project, so review its findings before treating them as confirmed bugs.

### What Scout looks like

![Scout home screen](docs/images/scout-home.png)

### Start a check

![Scout website check form](docs/images/scout-start-test.png)

Enter a public website you own or have permission to test, choose a check size, and select **Run agent**. When Scout finishes, open **Bug reports** to review its findings and screenshots.

## Run Scout on your computer

This starts both the Scout dashboard and browser-testing backend on your computer. It does not need a cloud backend or a payment card. You need Git, Python 3.12, and Node.js 20 or newer installed.

Open PowerShell and run:

```powershell
git clone https://github.com/joel912/scout-Ai.git
cd scout-Ai
powershell -ExecutionPolicy Bypass -File .\start-scout.ps1
```

On the first run, the launcher installs Scout's dependencies and Chromium. It then opens the dashboard at http://127.0.0.1:5173/. Keep the computer on while using Scout.

Scout explores a public website using live browser observations and a bounded action policy. It includes a FastAPI API, asynchronous Playwright workers, PostgreSQL persistence (SQLite is the local fallback), WebSocket events, and a React/TypeScript dashboard. Ollama is optional; rule-based exploration works without an LLM or paid key.

## Quick start with Docker

Install Docker Desktop, then from the project root run `docker compose up --build`. Open the dashboard at http://localhost:8080 and API docs at http://localhost:8000/docs. Stop with `docker compose down`; add `-v` if you also want to remove stored database data.

## Local development

1. Backend: `cd backend`, create/activate a Python 3.12 environment, `pip install -r requirements.txt`, and `playwright install chromium`.
2. Optional PostgreSQL: `docker compose up db -d`. Copy `backend/.env.example` to `backend/.env` to use its local database settings. Without that file the backend uses SQLite at `backend/agent.db`.
3. Start API from `backend/`: `uvicorn app.main:app --reload`.
4. Frontend: in another terminal `cd frontend`, run `npm install` then `npm run dev`. Open http://localhost:5173.


## What works

- Start, pause, resume, stop, and browse stored sessions.
- Observe visible controls and page text; explore controls with bounded, non-repeating actions.
- Optional Ollama decision selection with JSON validation and a deterministic rule fallback.
- Capture HTTP errors, console errors, failed requests, broken images, and failed interactions as potential or confirmed findings with logs and screenshots.
- Run a local axe-core accessibility scan on observed pages and record WCAG and best-practice violations with affected selectors and screenshots.
- Stream observations, decisions, actions, and issue events over WebSockets.
- Export session bug reports as a plain-language PDF with screenshots, or as JSON or CSV.

## Safety and scope

Only use this on sites you own or have permission to test. The API rejects non-HTTP URLs and non-public resolved destinations. Browser requests are rechecked and private, loopback, link-local, reserved, and metadata hosts are blocked. Destructive label matches are skipped and budget is capped. This project is an educational autonomous exploration tool, not a full replacement for security testing or scripted regression suites. Form fields are sampled without submitting forms; arbitrary authenticated workflows are not implemented.

## Configuration

See `backend/.env.example` and `frontend/.env.example`. Set `OLLAMA_MODEL`/`OLLAMA_URL` for local Ollama. The `LLM_*` settings are reserved for an OpenAI-compatible provider and do not yet drive decisions in this version.

## Verification

Backend checks: from `backend/`, run `pytest`. Frontend compile/build: from `frontend/`, run `npm run build`.
