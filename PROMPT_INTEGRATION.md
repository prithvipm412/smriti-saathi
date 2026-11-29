# Prompt for Claude Code — Integration (run on `main` after both branches are merged)

The backend (branch `backend`) and frontend (branch `frontend`) of **Smriti Saathi** were built in parallel against `API_CONTRACT.md`. They have now been merged into `main`. Your job is to make the full app work end to end and pass every submission check.

## Steps
1. Read `SMRITI_SAATHI_BUILD_PROMPT.md`, `API_CONTRACT.md` (especially "Contract change requests"), `PROMPT_CLAUDE_BACKEND.md` and `PROMPT_CODEX_FRONTEND.md`.
2. Reconcile every contract change request so frontend and backend agree. Fix whichever side is wrong; prefer the contract.
3. Run `docker compose up --build`. Fix any build errors (missing `package-lock.json`, wrong dist path, static mount, SPA fallback).
4. Open `http://localhost:3000` and confirm the landing page loads from the container. Check `/elder`, `/caregiver`, `/caregiver/report`, `/demo` all load (SPA fallback works on refresh).
5. Walk through every item in section 18 "Definition of done" of the master prompt. Use `curl` for API checks and describe what to check manually in Chrome for the microphone steps.
6. Search the frontend for forbidden words (dementia, diagnosis, cognitive score, decline stage, Alzheimer's) and remove them from any UI text.
7. Confirm the app starts with **no `.env` file** and no keys, and that `/api/integrations` shows "key not set".
8. Run `docker compose run --rm app pytest` and make sure all tests pass inside the container.
9. Fresh-clone test: clone the repo into `/tmp/smriti-check`, run `docker compose up --build` there on port 3000 (stop the other container first), and confirm it works with zero extra steps.
10. Make sure the README quick start matches reality exactly. Add the demo walkthrough.
11. Commit and push to `main`.

## Report back
- A checklist of section 18 with pass/fail for each item.
- Anything I must test manually in Chrome, as a short numbered list.
