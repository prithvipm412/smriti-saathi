# Prompt for Claude Code — Backend + Docker

You are one of two coding agents building **Smriti Saathi** in parallel. Another agent (Codex) is building the frontend in a separate git worktree at the same time.

## Read first
1. `SMRITI_SAATHI_BUILD_PROMPT.md` — the full product spec. Read all of it.
2. `API_CONTRACT.md` — the exact API both agents build against. **Implement it exactly.** If you must change a shape, append a note under "Contract change requests" in that file.

## You own (only touch these)
- `backend/` (everything inside)
- `Dockerfile`, `docker-compose.yml`, `.env.example`, `README.md`, `.gitignore`, `.dockerignore`

**Do not create or edit anything in `frontend/`.** That is the other agent's work and touching it will cause merge conflicts.

## What to build
From the master prompt, implement sections: 2 (backend parts), 3 (seed persona), 6 (interpreter), 7 (escalation engine), 8 (change from usual), 9 (game content, adaptation and scoring), 10 (seed data), 11 (API, as defined in `API_CONTRACT.md`), 13 (Docker), 14 (tests), 17 (README).

## Dev setup
- Python 3.11 virtual env inside `backend/.venv` (gitignored).
- Run locally with: `cd backend && uvicorn app.main:app --reload --port 8000`
- Enable CORS for `http://localhost:5173` in dev so the frontend agent can call you.
- Static frontend serving: in `main.py`, if the folder `/app/frontend_dist` (Docker) or `../frontend/dist` (local) exists, mount it at `/` with SPA fallback to `index.html` for any non-`/api` path. If it doesn't exist, serve a simple placeholder HTML page at `/` that says "Smriti Saathi backend is running. Frontend not built yet." Never a default server page.
- SQLite path: `/data/smriti.db` in Docker; `backend/data/smriti.db` locally (create folder if missing). Use an env var `DATA_DIR` with these defaults.

## Dockerfile (write it now, it is tested after the merge)
- Stage 1: `node:20-alpine`, `WORKDIR /frontend`, copy `frontend/package*.json`, run `npm ci`, copy `frontend/`, run `npm run build` (output in `/frontend/dist`).
- Stage 2: `python:3.11-slim`, `WORKDIR /app`, install `backend/requirements.txt`, copy `backend/` to `/app`, copy `/frontend/dist` to `/app/frontend_dist`, `ENV DATA_DIR=/data`, `EXPOSE 3000`, `CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3000"]`.
- `docker-compose.yml` exactly as in master prompt section 13. No `env_file`.
- `.dockerignore`: `**/node_modules`, `**/.venv`, `**/dist`, `**/data`, `.git`.

## Build order (commit after each, with a clear message)
1. FastAPI skeleton, DB models, `DATA_DIR`, `/api/health`, placeholder root page, virtual clock.
2. Seed data (section 10) + `/api/elder`, `/api/today`, `/api/week`, `/api/medicines`, `/api/settings`, `/api/contacts`, `/api/family` with generated SVG avatars.
3. Interpreter + lexicons (Latin and Devanagari) + `/api/interpret` + `tests/test_interpret.py` passing.
4. Engine tick loop (asyncio, every 5 s), dose materialization, dose ladder with UNIQUE-guarded steps, quiet hours, distress handling, SSE `/api/stream` with all events in the contract, elder online tracking, `/api/answers` (idempotent), `/api/distress`, outbox + optional Twilio, `/api/demo/*` + `tests/test_engine.py` passing.
5. Alerts endpoints with reasons in English and Hinglish, escalation step timelines and `next_actions`; `/api/system-health`; `/api/audit`; `/api/integrations`; `/api/outbox`.
6. Daily metrics + `/api/insights/change` + `tests/test_insights.py` passing. Emit `insights_update` when metrics change.
7. Games: word bank, `/api/games/next`, `/api/games/result` with fuzzy multi-language scoring and adaptation.
8. Voice messages (multipart upload, stored in `DATA_DIR/messages/`), `/api/report`, `/api/consent`, `/api/elder/pause`.
9. `.env.example`, `README.md` (section 17), `.gitignore`, `.dockerignore`.

## Verify as you go
- After step 4, prove exactly-once: a test that runs the tick function twice at the same virtual time and asserts each `dose_steps` row exists once, and a test that recreates the engine (simulated restart) with no duplicates.
- Use `curl` against `localhost:8000` to check every endpoint returns the contract shape.
- Run `pytest` before every commit from step 3 onward.

## Git
- You are on branch `backend`. Commit often. Push with `git push -u origin backend` after steps 4, 6 and 9 so work is never lost.

## Done when
- All endpoints and SSE events in `API_CONTRACT.md` exist and return the documented shapes.
- `pytest` passes.
- `uvicorn` starts with no `.env` and no keys, and `/api/integrations` shows "key not set" labels.
- Report back with a short summary of anything you added to "Contract change requests".
