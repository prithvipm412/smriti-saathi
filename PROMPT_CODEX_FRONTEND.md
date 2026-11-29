# Prompt for Codex — Frontend

You are one of two coding agents building **Smriti Saathi** in parallel. Another agent (Claude Code) is building the backend in a separate git worktree at the same time.

## Read first
1. `SMRITI_SAATHI_BUILD_PROMPT.md` — the full product spec. Read all of it.
2. `API_CONTRACT.md` — the exact API both agents build against. **Use it exactly.** If you need a different shape, append a note under "Contract change requests" in that file instead of inventing one.

## You own (only touch these)
- `frontend/` (everything inside)

**Do not create or edit anything outside `frontend/`** except appending to "Contract change requests" in `API_CONTRACT.md`. The backend, Dockerfile, compose file and README belong to the other agent.

## Stack (fixed)
React 18 + Vite + TypeScript + Tailwind CSS + Framer Motion + React Router + Recharts. Fonts: Noto Sans and Noto Sans Devanagari from Google Fonts with system fallbacks.

- `npm run build` must output to `frontend/dist` with **zero TypeScript errors**.
- Commit `package-lock.json` (the Docker build uses `npm ci`).
- `vite.config.ts`: dev server on port 5173, proxy `/api` to `http://localhost:8000` (SSE must pass through, so no buffering).
- Use relative URLs (`/api/...`) everywhere so the same build works inside Docker on port 3000.

## Mock mode (so you are not blocked by the backend)
- Create `src/mocks/` with fixtures that match `API_CONTRACT.md` exactly, including the seeded 14-day journey (stable days, then a missed dose, a missed check-in and more repeats) so the change card shows.
- `src/lib/api.ts` uses mocks **only** when `import.meta.env.VITE_USE_MOCK === "true"`. Default is the real API. Run `VITE_USE_MOCK=true npm run dev` while the backend isn't ready.
- Mock SSE: a small fake event emitter that fires `clock` every 5 s and lets the Demo panel trigger `reminder`, `checkin`, `game` events locally.
- When the backend is reachable at `localhost:8000`, switch to real mode and test against it.

## What to build
From the master prompt, implement sections: 4 (all screens), 5 (voice conversation engine), 9 (game UI and voice flow; scoring is done by the backend), 15 (design), plus the elder offline behaviour in section 7 (cached schedule, queued answers with idempotency keys, all `localStorage` access wrapped in try/catch).

Key details:
- `src/voice/recognizer.ts`: wrap `SpeechRecognition || webkitSpeechRecognition`, `lang` from elder settings (default `hi-IN`), `interimResults = false`, `maxAlternatives = 3`, 8-second no-speech timeout, return all alternatives with confidence. Handle `no-speech`, `audio-capture`, `not-allowed` errors with friendly Hinglish messages.
- `src/voice/tts.ts`: pick a `hi-IN` voice, else `en-IN`, else default; rate 0.85; return a promise that resolves when speech ends; handle Chrome's voices loading asynchronously (`voiceschanged`).
- `src/voice/machine.ts`: explicit reducer state machine `IDLE → SPEAKING → LISTENING → PROCESSING → NEXT | REPROMPT | BUTTON_FALLBACK → DONE`, exactly as section 5 describes, including one reprompt, then Haan/Nahi buttons for 30 s, then `no_response`.
- `src/voice/scripts.ts`: all elder-facing lines from section 5, templated with `{address}` and `{medicine}`.
- Every recognition result goes to `POST /api/interpret`. Act on `intent` and `flags`. Distress flag wins over everything. Speak `say` when present.
- Post `heard` after each prompt is spoken, then the final state, to `POST /api/answers` with a `crypto.randomUUID()` idempotency key and `latency_ms`.
- Elder screen listens to SSE `/api/stream?role=elder`; caregiver dashboard to `/api/stream?role=caregiver` and updates live with slide-in animations.
- Browser Notification on caregiver dashboard for `alert` events (ask permission once, gracefully handle denial).
- Voice message recording with `MediaRecorder` (max 30 s), upload as multipart to `POST /api/messages`.
- `/caregiver/report` printable (print CSS).
- Demo panel (route `/demo` and a collapsible floating panel on both screens) wired to `/api/demo/*`.
- "What your family can see" page linked from the elder consent screen and caregiver Settings.
- Chrome-only fallback message when speech APIs are missing; button answers must still work.
- No forbidden words anywhere in UI text: dementia, diagnosis, cognitive score, decline stage, Alzheimer's.

## Build order (commit after each, with a clear message)
1. Vite + Tailwind + Router skeleton, design tokens (section 15), Landing page, mock mode wiring.
2. Elder screen layout and button states with animations (no voice yet).
3. Voice modules (recognizer, tts, machine, scripts) + medicine reminder flow end to end against mocks.
4. Check-in flow, repeat-question replies, pause, distress screen with call button.
5. Caregiver dashboard: Today tab with live SSE updates, alerts with reasons, timelines and next actions, system health panel.
6. This week tab with Recharts and usual-range bands, Change from usual card.
7. Memory games UI and voice flow.
8. Messages (record, list, playback on elder screen at next check-in), Settings (incl. integrations panel), Audit log, Report page, consent flow, "What your family can see".
9. Demo panel, offline queue, polish, responsive check at phone width, `prefers-reduced-motion`.

## Verify as you go
- `npm run build` with zero errors before every commit.
- Test the real microphone flow in **Chrome** on `localhost` (mic permission works on localhost without HTTPS).
- Once the backend is running on port 8000, switch off mock mode and test every screen against it.

## Git
- You are on branch `frontend`. Commit often. Push with `git push -u origin frontend` after steps 3, 6 and 9.

## Done when
- All screens in section 4 work against the real backend.
- A medicine reminder can be answered by voice and by button, and the dashboard updates live.
- `npm run build` passes with zero errors and `frontend/dist` is produced.
- Report back with anything you added to "Contract change requests".
