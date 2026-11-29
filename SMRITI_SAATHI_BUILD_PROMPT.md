# Smriti Saathi — Master Build Prompt

You are building **Smriti Saathi**, a voice-first companion for elderly people with early memory decline, plus a dashboard for their family caregiver. This is a hackathon prototype that must be **reliable and production-quality in its core flow**, not a mockup. Read this whole file before writing code, then follow the build order in section 16 and verify each step before moving on.

---

## 0. Hard submission requirements (non-negotiable)

1. Public GitHub repo. From a **fresh clone**, `docker compose up --build` must start the entire app with no other steps.
2. The app is served on **port 3000** (`ports: - "3000:3000"`). Opening `http://localhost:3000` must show the app's main screen, never a default server page.
3. The app must start and show its main screen **without any secret keys and without a `.env` file**. Every key is optional. A feature that needs a key shows "key not set" and falls back gracefully.
4. Provide `.env.example` with placeholder values only.
5. All code is original. No starter templates.
6. **Do not use `env_file:` in docker-compose** (it fails when `.env` is missing). Use `environment:` with `${VAR:-}` defaults.

---

## 1. Product summary

Elderly people with memory decline are cared for at home by family members with no clinical training. They forget tablets, skip meals, repeat questions, get little mental stimulation, and nobody notices problems until a crisis.

Smriti Saathi gives the elder **one big button** and a calm voice that:
- checks in twice a day (food, medicine, need help?),
- reminds them about medicines and waits for a spoken "haan",
- escalates to family if there is no answer,
- raises an urgent alert on distress phrases ("main gir gayi", "dard ho raha hai"),
- plays short spoken memory games that adapt,
- answers repeated questions patiently and counts them,
- pauses on "Smriti band karo".

The caregiver gets an action-oriented dashboard: today's status, alerts with reasons and next actions, a weekly "change from usual" explanation, voice messages to the elder, and a doctor-ready summary. **It never diagnoses.**

The headline promise: **"A missed dose is never silently lost, and a reminder never fires twice."**

---

## 2. Tech stack (fixed — do not substitute)

- **Backend:** Python 3.11, FastAPI, Uvicorn, SQLAlchemy 2, SQLite at `/data/smriti.db` (Docker volume), Pydantic v2, `rapidfuzz` for fuzzy matching, `pytest`.
- **Frontend:** React 18, Vite, TypeScript, Tailwind CSS, Framer Motion, React Router, Recharts.
- **Speech (no keys needed):** browser Web Speech API.
  - `SpeechRecognition` / `webkitSpeechRecognition` with `lang = 'hi-IN'`, `interimResults = false`, `maxAlternatives = 3`.
  - `speechSynthesis`: prefer a `hi-IN` voice, fall back to `en-IN`, then default. Rate 0.85.
  - Note: Chrome's `hi-IN` recognizer returns **Devanagari** text, often mixed with English words. The interpreter must handle both scripts.
- **Optional keyed integrations** (only if env vars are set, otherwise disabled with visible "key not set" status):
  - `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` → real SMS. Otherwise SMS goes to an `outbox` table shown as "SMS (simulated)".
  - `SARVAM_API_KEY` → reserved for a future server-side STT/TTS adapter. Define the interface; implementing it is optional.
- **Real-time:** Server-Sent Events at `GET /api/stream` for both elder screen and dashboard.
- **Background engine:** a single asyncio task started on FastAPI startup that ticks every 5 seconds. All scheduling state lives in the database, never only in memory.
- **Packaging:** one container. Multi-stage Dockerfile: stage 1 `node:20-alpine` builds the frontend; stage 2 `python:3.11-slim` installs the backend and serves the built frontend from FastAPI at `/` with SPA fallback to `index.html`. API routes live under `/api`. Uvicorn listens on `0.0.0.0:3000`.

---

## 3. Personas and seed data

- **Elder:** Shanti Sharma, 74, addressed as **"Mummy"**, speaks Hindi and English mixed.
- **Primary caregiver:** Rohan Sharma (son). **Backup contact:** Meera Sharma (daughter). Use placeholder phone numbers like `+91 90000 00001`.
- **Medicines:** "BP ki dawai" at 09:00 and 21:00; "Sugar ki dawai" at 14:00.
- **Check-ins:** 09:30 and 19:00. **Memory game:** right after the evening check-in.
- **Family photos:** do NOT use real photos of people. Generate simple illustrated SVG avatars (initials on soft shapes, navy palette) for "Rohan (beta)", "Meera (beti)", "Arjun (pota)". Caregivers can upload their own photos in Settings.

All elder-facing text is templated with `{address}` (default "Mummy") so families can change it.

---

## 4. Screens

### 4.1 Landing `/`
Two large cards: **"Elder companion"** → `/elder`, **"Caregiver dashboard"** → `/caregiver`. A small link to Demo controls. Navy theme, smooth entrance animation. This is the main screen judges see first.

### 4.2 Elder screen `/elder`
- Full screen, minimal, high contrast: very large current time, date in Hindi and English, one family photo, and **one huge round button (min 220 px)** labelled **"Baat karein"**.
- Button states with animation: idle (soft pulsing ring), speaking (gentle glow), listening (live waveform bars).
- Status chip, large text: "Sun rahi hoon…" (listening), "Bol rahi hoon…" (speaking), "Ruki hui hoon" (paused).
- **The microphone is only active during a conversation.** Never always-on.
- Fallback answer buttons appear only when needed: **"Haan"** (green) and **"Nahi"** (grey), min 96 px tall.
- All text ≥ 28 px. Works with touch only.
- If `SpeechRecognition` is unavailable: show "Kripya Chrome browser use karein" and allow button answers so the flow still works.
- Scheduled events (reminder, check-in, game) arrive via SSE and start a conversation automatically, with a soft chime first.

### 4.3 Caregiver dashboard `/caregiver`
Tabs: **Today · This week · Alerts · Messages · Settings · Audit log**, plus a "Doctor summary" button.

- **Today:** active alerts pinned at top (severity colour, reason, next-action buttons). Medicine cards per dose with status: pending, reminded, confirmed, declined, unclear, missed, with times. Meals, mood (good/okay/low), help requests, repeated-question count. Elder device status: online/offline.
- **Next-action buttons:** "Call Mummy" (`tel:` link), "Mark handled", "Adjust reminder time", "Send voice message".
- **This week:** Recharts line/bar charts for check-in completion %, dose adherence %, game score, repeated questions per day, unclear-answer rate, each with a shaded "usual range" band. The **Change from usual** card (section 8) sits at the top.
- **Alerts:** list with severity filter. Each alert shows why it fired, the escalation timeline (each step with timestamp), and links to the structured events behind it. Never audio.
- **Messages:** record a voice message (MediaRecorder, max 30 s), list with played/unplayed status. Unplayed messages play at the elder's next check-in.
- **Settings:** elder profile, address term, language, medicines (add/edit/delete), check-in times, contacts (primary/backup), quiet hours, alert sensitivity (low/normal/high), pause/resume monitoring, photo uploads, and an **Integrations** panel showing "SMS: key not set — simulated" etc.
- **Audit log:** paginated table of every reminder, retry, answer, alert, acknowledgement, consent change and setting change.
- **System health panel** (on Today, collapsible): duplicate reminders (must show 0), median distress-to-alert latency, % of check-ins converted to valid structured records, % unclear answers.
- **Doctor summary** `/caregiver/report`: printable page with last 14 days of adherence, check-in completion, game trend, repeat trend, alerts. Footer: "This summary supports a conversation with a doctor. It is not a diagnosis."

### 4.4 Demo controls `/demo` (also a small floating panel on both screens, collapsible)
Essential for the demo video.
- **Time speed:** 1× or 60× (1 virtual minute = 1 real second). The engine uses a virtual clock stored in the DB.
- Buttons: "Trigger medicine reminder now", "Trigger check-in now", "Trigger memory game now", "Simulate no response" (elder screen ignores the next prompt), "Reset and reseed demo data".

---

## 5. Voice conversation engine (frontend, `src/voice/`)

Implement a explicit state machine (reducer): `IDLE → SPEAKING → LISTENING → PROCESSING → (NEXT | REPROMPT | BUTTON_FALLBACK) → DONE`.

Rules:
1. One question at a time, short sentences, TTS rate 0.85.
2. After speaking, listen for up to **8 seconds** for speech to start. Elderly speakers pause longer.
3. Silence → reprompt **once** with simpler wording. Second failure → show Haan/Nahi buttons for 30 s. Still nothing → record `no_response`.
4. Send all recognition alternatives with confidence to `POST /api/interpret` and act on the result.
5. Confirm before saving: "Achha, aapne dawai le li. Shukriya."
6. Measure response latency (end of TTS to first speech) and send it with each answer.
7. Every answer is POSTed with a client-generated idempotency key. If offline, queue answers in `localStorage` (wrapped in try/catch) and retry when back online.
8. Cache today's schedule locally so the elder screen can still speak reminders if the network drops.

Scripts live in `src/voice/scripts.ts` (Latin-script Hindi for TTS):

- **Check-in:** "Namaste {address}, aapne khana kha liya?" → "Aaj mann kaisa hai?" (mood: good/okay/low) → "Kuch madad chahiye?" → no: "Theek hai, main baad mein phir baat karungi." Then play any unplayed family voice messages: "Rohan ne aapke liye ek sandesh bheja hai."
- **Medicine:** "{address}, {medicine} ka time ho gaya. Le lijiye aur haan boliye." → yes: "Shukriya, maine note kar liya." → no/declined: "Koi baat nahi, main Rohan ko bata deti hoon." (declined status, low alert).
- **Unclear:** "Maaf kijiye, main samajh nahi paayi. {simple yes/no question}"
- **Contradiction:** "Saaf bataiye {address}, {question}, haan ya nahi?"
- **Distress:** "Main abhi Rohan ko bula rahi hoon. Aap shaant rahiye." + big "Rohan ko call karein" button.
- **Pause:** "Theek hai, main chup hoon. Jab chahein button dabaiye." Resume when the button is pressed or the caregiver resumes.

---

## 6. Interpreter (backend `app/interpret/`, deterministic, fully unit-tested)

`POST /api/interpret` input: `{alternatives: [{text, confidence}], expected: "yes_no" | "mood" | "free" | "game_words" | "photo_name" | "sequence", context}`.
Output: `{intent, value, confidence, flags: [...]}` where flags may include `distress`, `pause`, `repeat_question:<id>`, `contradiction`, `off_topic`.

**Normalization:** Unicode NFC, lowercase, strip punctuation, collapse spaces. Match across all alternatives with `rapidfuzz` (partial/token ratio). Lexicons in **both Devanagari and Latin**:

- **YES:** haan, haa, ha, haanji, ji, ji haan, yes, yeah, okay, theek hai, le li, le liya, kha liya, kha li, kar liya, ho gaya · हाँ, हां, हा, हाँजी, जी, जी हाँ, ठीक है, ले ली, ले लिया, खा लिया, खा ली, कर लिया, हो गया
- **NO:** nahi, nahin, na, no, abhi nahi, nahi li, nahi khaya · नहीं, नही, ना, अभी नहीं, नहीं ली, नहीं खाया
- **DISTRESS:** gir gaya, gir gayi, gir gai, dard, dard ho raha, madad, madad karo, bachao, help, i fell, fell down, pain, chakkar, saans nahi aa rahi · गिर गया, गिर गई, गिर गयी, दर्द, मदद, मदद करो, बचाओ, चक्कर, सांस नहीं
- **PAUSE:** smriti band karo, band karo, chup ho jao, stop · स्मृति बंद करो, बंद करो, चुप हो जाओ
- **REPEAT QUESTIONS** (answer and count each):
  - `day`: aaj kaunsa din hai, aaj kya din hai · आज कौन सा दिन है → speak weekday and date.
  - `time`: kitne baje hain, time kya hua · कितने बजे हैं → speak the time.
  - `family`: beta kab aayega, rohan kahan hai · बेटा कब आएगा → play the latest caregiver message if one exists; otherwise "Main Rohan ko bata deti hoon ki aap unhe yaad kar rahi thi" and create a low-severity info alert. **Never invent facts** about family plans.
- **MOOD:** good (achha, badhiya, theek, अच्छा, बढ़िया), okay (theek thaak, chalta hai), low (udaas, thaki, accha nahi, उदास, थकी).

**Safety rules (enforce in code and test):**
1. **Distress is checked first**, on every utterance, in every state. If any alternative fuzzy-matches a distress phrase at ≥ 75, raise `distress` even when everything else is unclear. A false alarm is safer than a missed fall.
2. **Never mark a medicine as taken** unless intent is YES with confidence ≥ 0.6. Otherwise `unclear`.
3. Both YES and NO tokens present ("haan… nahi… pata nahi") → `unclear` + `contradiction`.
4. Normalized text shorter than 2 characters, or confidence < 0.4 → `unclear`.
5. Text that matches nothing expected and no flags (TV speech, other people) → `off_topic`; the frontend gently repeats the question.

---

## 7. Escalation engine (backend `app/engine/`) — reliability is the headline feature

### Tables
`elder`, `contacts`, `medicines`, `doses (id, medicine_id, scheduled_at, status)`, `dose_steps (dose_id, step, executed_at, UNIQUE(dose_id, step))`, `checkins`, `checkin_answers`, `alerts (id, kind, severity, reason, source_ref, status open|acknowledged|handled, created_at, ack_at, handled_at)`, `alert_steps (alert_id, step, executed_at, UNIQUE(alert_id, step))`, `outbox (channel, recipient, body, status, created_at)`, `answers (idempotency_key UNIQUE, ...)`, `game_sessions`, `repeat_events`, `voice_messages`, `daily_metrics`, `settings`, `clock (speed, offset)`, `consents`, `audit_log`.

### Rules
- **Materialize doses** for the next 24 virtual hours at startup and every tick, idempotently via `UNIQUE(medicine_id, scheduled_at)`.
- **Dose ladder** (virtual minutes after scheduled time), stopping the moment the dose is confirmed or declined:
  - T+0 `remind_1`: SSE event to elder screen; it speaks the reminder.
  - T+5 `remind_2`: second reminder.
  - T+15 `alert_caregiver`: medium alert to primary caregiver (SSE + browser Notification).
  - T+30 `alert_backup`: alert to backup contact.
  - Caregiver alert still unacknowledged 10 minutes after it fired → `sms_fallback` (Twilio if configured, else outbox "simulated").
  - T+60 with no confirmation → dose status `missed`.
- **Exactly once:** every step is written with an insert guarded by the unique constraint. On `IntegrityError`, skip. Running the tick twice, or restarting the container, must never duplicate a reminder or alert.
- **Distress:** immediate critical alert. Bypasses quiet hours. SSE + Notification + SMS/outbox at once. Record latency from utterance timestamp to alert creation.
- **Check-ins:** no response after fallback → low alert. Two consecutive missed check-ins → medium alert.
- **Quiet hours:** non-critical alerts are queued and delivered when quiet hours end.
- **Reply states** stored for each prompt: `heard` (TTS played), `confirmed`, `declined`, `unclear`, `no_response`.
- **Elder device offline** (no SSE client connected when a reminder is due): log `elder_device_offline`, show it on the dashboard, and continue the ladder so the caregiver is still alerted at T+15.
- **Audit log:** every step, answer, alert, acknowledgement, consent and settings change.

---

## 8. Change from usual (backend `app/insights/`)

Compute `daily_metrics` per virtual day: check-in completion (0–1), dose adherence (0–1), unclear-answer rate, repeated questions count, game score (0–1), median response latency.

- **Baseline:** mean and standard deviation over the prior up-to-14 days, excluding the last 3. Requires at least 5 days; otherwise show "Mummy ka usual pattern seekh rahi hoon — X of 5 days".
- **Flag** when the last-3-day mean differs from baseline by > 2 standard deviations on at least 2 metrics, or > 3 on one metric. Also apply minimum absolute deltas so tiny baselines don't over-trigger: completion −25 points, repeats +3/day, game score −0.2, adherence −20 points.
- **Card content**, always these five parts:
  1. What changed (plain sentences)
  2. Since when
  3. Based on how many days of data
  4. Suggested next actions (call, check medicines, discuss with doctor)
  5. What we don't know ("This may have a simple reason, like a bad night's sleep or a cold.")
- Example (show both languages): "Pichhle 3 dinon mein Mummy ne 2 check-in miss kiye aur aam taur se zyada sawaal dohraaye. Akele iska matlab kuch na ho, lekin unhe call karein ya doctor se baat karein." / "In the last 3 days, Mummy missed 2 check-ins and repeated questions more than usual. This may not mean anything on its own, but consider calling her or discussing it with her doctor."
- **Forbidden words anywhere in the UI:** dementia, diagnosis, cognitive score, decline stage, Alzheimer's.

---

## 9. Memory games (voice-only answers)

- **Word recall:** bank of 40 everyday bilingual words with all forms (e.g. chai/tea/चाय, ghadi/clock/घड़ी, kitaab/book/किताब, paani/water/पानी, phool/flower/फूल). Start with 3 words. Say the words, ask one filler question ("Aaj mausam kaisa hai?"), then ask for the words. Score correct words in any language form with fuzzy matching. After 3 sessions with ≥ 2/3 correct → +1 word (max 5). After 2 sessions with ≤ 1/3 → −1 word (min 2).
- **Photo naming:** show a family avatar or uploaded photo, ask "Yeh kaun hai?", accept name or relation ("Rohan", "beta", "बेटा").
- **Sequence:** "Mere baad boliye: ek, chaar, saat." Accept Hindi/English/Devanagari numbers. Length 3–5, adaptive.
- **Tone:** praise every attempt ("Bahut achha!"), never say "galat". If they get none, say "Koi baat nahi, kal phir khelenge."
- Store score per session.

---

## 10. Seed data — the 7-day demo journey

"Reset and reseed" (also run automatically on first start if the DB is empty) creates 14 days of history ending yesterday (virtual time):
- **Days −14 to −3:** stable routine. ~95% doses confirmed, check-ins complete, 0–1 repeated questions/day, game score ~0.8, normal latency.
- **Day −2:** one missed BP evening dose with its full escalation ladder recorded (remind_1, remind_2, alert_caregiver, acknowledged by Rohan).
- **Day −1:** one missed check-in, 4–5 repeated questions, game score ~0.5, longer response latency.
- One past distress alert that was a false alarm, marked handled, so the alert timeline is visible.

Result: the **Change from usual** card is visible as soon as the dashboard opens.

---

## 11. API (FastAPI, all under `/api`)

- `GET /api/health`
- `GET /api/stream?role=elder|caregiver` (SSE)
- `POST /api/interpret`
- `POST /api/answers` (idempotent by key)
- `GET /api/today`, `GET /api/week`, `GET /api/insights/change`
- `GET/POST/PUT/DELETE /api/medicines`, `GET/PUT /api/settings`, `GET/PUT /api/contacts`
- `GET /api/alerts`, `POST /api/alerts/{id}/ack`, `POST /api/alerts/{id}/handle`
- `POST /api/distress`
- `GET/POST /api/messages` (multipart upload), `GET /api/messages/{id}/audio`, `POST /api/messages/{id}/played`
- `GET /api/games/next`, `POST /api/games/result`
- `GET /api/report`
- `GET /api/audit?page=`
- `GET /api/system-health`
- `POST /api/consent`
- `POST /api/demo/speed`, `POST /api/demo/trigger/{kind}`, `POST /api/demo/reseed`
- `GET /api/integrations` (which keys are set, never their values)

---

## 12. Repository structure

```
smriti-saathi/
├── docker-compose.yml
├── Dockerfile
├── .env.example
├── README.md
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py            # FastAPI app, static serving, startup engine
│   │   ├── db.py, models.py, schemas.py
│   │   ├── clock.py           # virtual clock
│   │   ├── interpret/         # lexicons.py, interpreter.py
│   │   ├── engine/            # scheduler.py, ladder.py, notify.py
│   │   ├── insights/          # metrics.py, change.py
│   │   ├── games/             # words.py, adapt.py
│   │   ├── seed.py
│   │   └── routes/            # one file per area
│   └── tests/                 # test_interpret.py, test_engine.py, test_insights.py
└── frontend/
    ├── package.json, vite.config.ts, tailwind.config.ts
    └── src/
        ├── voice/             # machine.ts, recognizer.ts, tts.ts, scripts.ts
        ├── pages/             # Landing, Elder, Caregiver/*, Report, Demo
        ├── components/
        └── lib/api.ts, lib/sse.ts
```

---

## 13. Docker

**docker-compose.yml** (exact shape):

```yaml
services:
  app:
    build: .
    ports:
      - "3000:3000"
    volumes:
      - smriti-data:/data
    environment:
      - TWILIO_ACCOUNT_SID=${TWILIO_ACCOUNT_SID:-}
      - TWILIO_AUTH_TOKEN=${TWILIO_AUTH_TOKEN:-}
      - TWILIO_FROM_NUMBER=${TWILIO_FROM_NUMBER:-}
      - SARVAM_API_KEY=${SARVAM_API_KEY:-}
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:3000/api/health')"]
      interval: 15s
      timeout: 5s
      retries: 5
volumes:
  smriti-data:
```

**Dockerfile:** multi-stage as described in section 2. Final command: `uvicorn app.main:app --host 0.0.0.0 --port 3000`.

**.env.example:**
```
# All optional. The app runs fully without any of these.
TWILIO_ACCOUNT_SID=your_twilio_sid_here
TWILIO_AUTH_TOKEN=your_twilio_token_here
TWILIO_FROM_NUMBER=+10000000000
SARVAM_API_KEY=your_sarvam_key_here
```

---

## 14. Tests (must pass)

- `test_interpret.py`: yes/no in Latin and Devanagari; Hinglish mixed sentences; contradiction → unclear; distress detected inside noisy unclear text; medicine never "taken" on low confidence; pause command; each repeat question.
- `test_engine.py`: running the tick twice creates each ladder step exactly once; simulated restart creates no duplicates; confirmation at T+3 stops the ladder; quiet hours queue non-critical alerts but not distress; SMS fallback goes to outbox when Twilio is unset.
- `test_insights.py`: seeded data triggers the change card; fewer than 5 baseline days shows the learning message; forbidden words never appear in generated text.

---

## 15. Design

- **Palette (CSS variables):** `--navy-950 #07142E`, `--navy-900 #0B1B3A`, `--navy-700 #13306B`, `--navy-500 #1E4BA3`, `--navy-100 #E6ECF8`, accent marigold `#F2B544`, success `#2E9E6B`, danger `#D64545`, background `#F5F7FB`.
- **Elder screen:** deep navy background, white text, marigold button ring. Maximum contrast, nothing small.
- **Dashboard:** light background, navy headers, clean cards with soft shadows, rounded 16 px corners.
- **Fonts:** "Noto Sans" and "Noto Sans Devanagari" from Google Fonts, with system fallbacks.
- **Motion:** Framer Motion, 200–400 ms ease-out transitions, pulsing button ring, waveform while listening, cards that slide in on SSE updates. Respect `prefers-reduced-motion`.
- Fully usable on a phone screen (caregiver) and a cheap tablet or phone (elder).

---

## 16. Build order (verify after each step, commit after each)

1. Skeleton: Dockerfile, compose, FastAPI serving the built React landing page. `docker compose up --build` → `localhost:3000` shows the landing page.
2. Models, seed data, `/api/health`, dashboard **Today** tab reading seeded data.
3. Interpreter with lexicons + `test_interpret.py` passing.
4. Virtual clock, engine tick, dose ladder, SSE, demo controls + `test_engine.py` passing.
5. Elder screen voice loop: medicine reminder end to end (speak → listen → interpret → confirm → dashboard updates live).
6. Check-in flow, repeat questions, pause command, distress flow.
7. Dashboard alerts with reasons, timelines, next actions, outbox, system health panel.
8. Insights: daily metrics, change card, weekly charts + `test_insights.py` passing.
9. Memory games with adaptation.
10. Voice messages, doctor summary, consent flow, "What your family can see" page, Settings.
11. README, `.env.example`, polish, then the fresh-clone test (section 18).

**If time runs short, cut in this order:** sequence game → doctor summary → voice messages → photo naming. Never cut the reliability engine, distress handling or the interpreter safety rules.

---

## 17. README must include

- One-paragraph description and the problem.
- Quick start: `git clone …` → `docker compose up --build` → open `http://localhost:3000` **in Chrome** and allow microphone access.
- Demo walkthrough: open `/elder` and `/caregiver` side by side, set speed to 60×, trigger a reminder, say "haan", then trigger another and stay silent to watch escalation; say "main gir gayi" to see a critical alert.
- Architecture diagram (text or Mermaid).
- Reliability guarantees (exactly-once steps, restart-safe, offline queue).
- Privacy: mic only during conversations; the server never receives or stores the elder's audio, only text answers; browser speech recognition may be processed by the browser vendor's speech service; caregiver voice messages are stored locally in the Docker volume.
- Optional keys and what each enables.
- "Not a medical device. Does not diagnose."
- How to run tests: `docker compose run --rm app pytest`.

---

## 18. Definition of done

- [ ] Fresh clone in a new folder, no `.env`, `docker compose up --build` → `http://localhost:3000` shows the landing page.
- [ ] In Chrome: trigger medicine reminder, say "haan" → dashboard shows "confirmed" within 2 seconds.
- [ ] At 60× with no response: second reminder at ~5 s, caregiver alert at ~15 s, backup alert at ~30 s, SMS (simulated) after that. No duplicates in the audit log.
- [ ] Saying "main gir gayi" or "मदद करो" → critical alert on the dashboard in under 3 seconds.
- [ ] "Smriti band karo" pauses; button resumes.
- [ ] Change-from-usual card shows on first load from seeded data.
- [ ] Memory game runs and adjusts difficulty.
- [ ] Integrations panel shows "key not set" for every missing key, and nothing crashes.
- [ ] All pytest tests pass.
- [ ] No forbidden diagnostic words anywhere in the UI.
