# Smriti Saathi: Finale Build Plan (Build for Bharat, Scaler × Wispr Flow)

**Finale:** Sun 13 Dec 2026, 7:30 AM – 8:00 PM, Scaler campus, Electronic City.
**Team:** Stark Industry Interns.
**Round 3:** continues the Round 2 prototype; the official brief is still pending. Re-check this plan against it when it arrives.

About 500 teams will be at the finale. Judges spend a few minutes per team, so we win on two things:
1. A demo that **never breaks** and shows a complete story in 2–3 minutes.
2. Having an answer for **every question a judge can ask** (AI, Bharat, privacy, safety, scale, business, cost).

---

## 0. Audit of the current build (9 Dec)

What works: 60/60 backend tests pass and the frontend builds. The exactly-once escalation ladder, distress detection, Hinglish and Devanagari interpreter, change-from-usual insight, games, voice messages, doctor summary and demo controls all exist.

Bugs found while running the app (fix first, P0):

| # | Bug | Why it matters |
|---|-----|----------------|
| B1 | Times are formatted in the **browser's** time zone. The 09:00 BP dose shows as "03:30 am" on a non-IST machine. | A judge's laptop or a deployed demo shows nonsense times. |
| B2 | The header says "Shanti is offline" while the Today card says "Device: Online", and the dot is green either way. | A visible contradiction on the first screen. |
| B3 | The dashboard starts from **mock fixtures** (`mocks/fixtures.ts`) and silently keeps them if the API fails. | It can show fake data as if real. It should show a clear "can't reach server" state. |
| B4 | Today shows only the morning check-in. Meals, mood, help requests and the evening slot are missing. | The spec promises these, and they are the core caregiver value. |
| B5 | Tabs are local state. `/caregiver/week` and `/caregiver/alerts` show Today, and refreshing loses the tab. | Deep links and back button break during the demo. |
| B6 | The doctor summary shows "Game 0%" for a day with no game, and the "It is not a diagnosis" disclaimer line is missing. | Misleading data and a missing safety line. |
| B7 | The change card mentions "more unclear answers" while system health shows `unclear_rate 0.0`, and median distress latency shows 0 ms. | Numbers that contradict each other get noticed. |
| B8 | The frontend source is minified one-liners. | Judges who open the repo see unreadable code. Run Prettier. |
| B9 | The caregiver dashboard has **no login**. | "Who can see Mummy's data?" is an obvious judge question. |

---

## 1. The finale story (what judges see)

> "1 in 3 Indian families has an elder at home. When memory starts slipping, the son in Bengaluru finds out about the missed BP tablets only when Mummy is in hospital. Smriti Saathi is a voice companion that speaks Mummy's language and makes sure a missed dose is never silently lost."

**Demo script (target 2:30), rehearsed until boring:**
1. (0:00) Problem in one line with one statistic. The landing page is on screen.
2. (0:20) Elder screen: a medicine reminder fires. **Live voice:** "haan, le li". The caregiver dashboard turns green within 2 s.
3. (0:50) Second reminder: stay silent. At 60× speed the ladder runs: second reminder, caregiver alert, WhatsApp/SMS, backup contact. **Zero duplicates** shown in system health.
4. (1:20) "Main gir gayi". A critical alert appears in under 3 s, bypassing quiet hours.
5. (1:40) Memory game round, then the "Change from usual" card and doctor summary.
6. (2:10) Why it's Bharat-ready: Hindi, Kannada and more; works on a ₹6k Android; offline-safe; no raw audio leaves the phone.
7. (2:30) Ask and close.

**Backup plan:** a recorded demo video on the laptop (offline), the app running **locally** (not only on Render, which sleeps), and touch-button fallbacks for a noisy hall.

---

## 2. Build backlog, prioritized

### P0: must ship (robustness; do first)
- [ ] B1–B7 fixes above. Format all times with `timeZone: 'Asia/Kolkata'` (or the elder's tz setting).
- [ ] Real error and loading states everywhere (no silent mock fallback). Show an "offline, retrying" banner on SSE disconnect, with auto-reconnect and backoff.
- [ ] **Noisy-venue mode:** a push-to-talk hold option, a stronger fallback to Haan/Nahi buttons, and a visible transcript of what was heard ("Suna: 'haan le li'") so judges see the AI understanding.
- [ ] End-to-end Playwright smoke test of the full demo flow (reminder, confirm, escalate, distress, game), run in CI (GitHub Actions) together with pytest.
- [ ] Run locally with one command (`docker compose up`) and test on the actual demo laptop. Keep Render as a secondary option and warm it before judging.
- [ ] One-click "Reset demo" that also clears the browser state of both screens.

### P1: the "where is the AI?" and Wispr Flow answer (high judge impact)
- [ ] **Smarter understanding with LLM fallback:** keep the deterministic interpreter (safety rules stay in code). Only when the result is `unclear`/`off_topic`, call an LLM to map the utterance to the expected slot. **Distress and medicine-taken decisions never depend on the LLM alone.** Optional key, graceful fallback.
- [ ] **Free conversation companion mode:** "Baat karein" without a scheduled task becomes a gentle chat (loneliness is the real problem). Guardrails: no medical advice, no invented family facts, distress always checked first. It logs topics, not transcripts.
- [ ] **Server-side Indic STT/TTS (Sarvam) adapter**, already stubbed. Better Hinglish and regional accuracy than Chrome. Browser speech stays the fallback.
- [ ] **Caregiver voice-first:** Rohan dictates a note or command ("Mummy ki sugar ki dawai 2 baje se 3 baje kar do") and it becomes a structured settings change with a confirmation. This is the Wispr Flow "voice as input" angle.
- [ ] LLM-written weekly summary for the caregiver (plain language, bilingual), grounded only in metrics, with the forbidden-words check enforced.

### P2: Bharat-scale features (differentiators)
- [ ] **Regional languages:** add Kannada and Tamil (or Marathi/Bengali) lexicons plus TTS. "Build for Bharat" judges will ask about this.
- [ ] **WhatsApp alerts** to the caregiver (more Indian than SMS). Simulated outbox without keys.
- [ ] **Phone-call (IVR) reminder** for elders without a smartphone: a missed-dose escalation calls the landline or feature phone. Can be simulated with a clear design.
- [ ] **PWA:** installable on the elder's Android, wake lock, full-screen kiosk mode, works through network drops.
- [ ] Multi-elder / multi-family support (data model is ready for it) and a simple caregiver PIN login (fixes B9).

### P3: pitch collateral (done in parallel by a teammate)
- [ ] 6–8 slide deck: problem, persona, demo, architecture, safety, Bharat scale, business model, team.
- [ ] Judge Q&A sheet (section 3) memorized by all three.
- [ ] 2-minute demo video as the offline backup.
- [ ] README polish: GIFs, architecture diagram, "how we use AI", safety section.

---

## 3. Judge questions: prepared answers

| Question | Answer / where it's built |
|---|---|
| Where's the AI? | Speech understanding across Hindi, English and Devanagari, LLM fallback for unclear answers, adaptive games, change-from-usual detection, companion chat. Safety-critical paths are deterministic and tested. |
| How is this different from a reminder app? | It closes the loop: it waits for a spoken confirmation, escalates exactly once per step, detects distress, and notices gradual change. Alarms don't do any of that. |
| What if speech recognition fails? | It reprompts once in simpler words, then shows big Haan/Nahi buttons. Low confidence is never treated as "taken". The ladder still escalates. |
| False alarms? | We deliberately bias toward false-positive distress ("a false alarm is safer than a missed fall"). The caregiver marks it handled, and it's logged. |
| Privacy / DPDP Act 2023? | Mic only during a conversation, no raw audio stored on the server, explicit consent screen, "what your family can see" page, audit log of every action, data stays in the family's deployment. |
| Is it a medical device? | No. It never diagnoses. Forbidden-word tests enforce that, and the doctor summary says it supports a conversation with a doctor. |
| Reliability? | Exactly-once via DB unique constraints, restart-safe, quiet hours queue instead of drop, idempotent answers, offline queue. System health shows 0 duplicates live. |
| Scale and cost? | Browser speech costs ₹0. Optional Sarvam/LLM costs a few paise per check-in. One small server handles thousands of elders (SSE plus a 5 s tick). |
| Elders without smartphones? | IVR phone-call reminders (P2), and a ₹5–6k Android tablet in kiosk mode. |
| Business model? | Free for families. B2B2C through eldercare providers, hospitals (post-discharge adherence), and insurers who benefit from adherence. |
| What did you build in Round 3? | List the P0/P1 items shipped, with a before/after. |

---

## 4. Finale-day checklist
- [ ] Laptop and charger, government photo ID, the acknowledgement email (arrives by Fri 11 Dec EOD), a headset with mic.
- [ ] The app runs locally with **no internet**. Speech recognition in Chrome needs internet, so the button fallback must be ready.
- [ ] Two browser windows pre-arranged: elder and caregiver side by side, demo panel at 60×.
- [ ] Phone hotspot as a backup network.
- [ ] Offline video backup on the desktop.
- [ ] Each teammate knows which judge questions they answer.
