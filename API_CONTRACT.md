# Smriti Saathi — API Contract (shared by backend and frontend)

Both agents must follow this file **exactly**. If something here is missing or wrong, add a note at the bottom under "Contract change requests" instead of silently inventing a different shape.

- All routes are under `/api`. JSON in and out unless stated.
- Timestamps are ISO 8601 strings in **virtual time** (see demo clock), with timezone offset, e.g. `"2026-11-29T09:00:00+05:30"`.
- Dev setup: backend runs on `http://localhost:8000`; frontend Vite dev server on `http://localhost:5173` proxies `/api` to the backend. In Docker, both are served from one container on port 3000.

---

## Shared types

```ts
type DoseStatus = "pending" | "reminded" | "confirmed" | "declined" | "unclear" | "missed";
type ReplyState = "heard" | "confirmed" | "declined" | "unclear" | "no_response";
type Severity = "info" | "low" | "medium" | "critical";
type AlertStatus = "open" | "acknowledged" | "handled";
type AlertKind = "missed_dose" | "declined_dose" | "missed_checkin" | "distress" | "family_question" | "device_offline";

interface Step { step: string; executed_at: string; }

interface Alert {
  id: number;
  kind: AlertKind;
  severity: Severity;
  reason: string;            // plain English sentence: why it fired
  reason_hi: string;         // same in Hinglish
  status: AlertStatus;
  created_at: string;
  ack_at: string | null;
  handled_at: string | null;
  steps: Step[];             // escalation timeline, oldest first
  source_ref: { type: "dose" | "checkin" | "utterance" | "device"; id: number | null };
  next_actions: Array<{ label: string; action: "call_elder" | "call_backup" | "open_meds" | "send_message" | "mark_handled" }>;
}

interface Dose {
  id: number;
  medicine_id: number;
  medicine_name: string;     // e.g. "BP ki dawai"
  scheduled_at: string;
  status: DoseStatus;
  steps: Step[];
}

interface Checkin {
  id: number;
  slot: "morning" | "evening";
  scheduled_at: string;
  status: "pending" | "completed" | "missed";
  answers: {
    ate: "yes" | "no" | "unclear" | null;
    mood: "good" | "okay" | "low" | "unclear" | null;
    needs_help: "yes" | "no" | "unclear" | null;
  };
}

interface Elder {
  id: number;
  name: string;              // "Shanti Sharma"
  address_term: string;      // "Mummy"
  language: "hi-IN" | "en-IN";
  photo_url: string | null;
  paused: boolean;
  consent_given: boolean;
}
```

---

## Endpoints

### Health and clock
- `GET /api/health` → `{ "status": "ok", "virtual_now": string, "speed": 1 | 60 }`

### Elder
- `GET /api/elder` → `Elder`
- `POST /api/elder/pause` body `{ "paused": boolean, "by": "elder" | "caregiver" }` → `Elder`
- `POST /api/consent` body `{ "given": boolean, "method": "voice" | "button" }` → `Elder`

### Today and week
- `GET /api/today` →
```json
{
  "date": "2026-11-29",
  "virtual_now": "…",
  "elder": { "...": "Elder" },
  "device_online": true,
  "doses": [ "Dose" ],
  "checkins": [ "Checkin" ],
  "repeat_count": 2,
  "open_alerts": [ "Alert" ]
}
```
- `GET /api/week` →
```json
{
  "days": [
    { "date": "2026-11-23", "checkin_completion": 1.0, "dose_adherence": 1.0, "unclear_rate": 0.05,
      "repeat_count": 1, "game_score": 0.8, "median_latency_ms": 2100 }
  ],
  "baseline": {
    "checkin_completion": { "mean": 0.97, "std": 0.04 },
    "dose_adherence": { "mean": 0.95, "std": 0.05 },
    "unclear_rate": { "mean": 0.06, "std": 0.03 },
    "repeat_count": { "mean": 0.8, "std": 0.6 },
    "game_score": { "mean": 0.8, "std": 0.07 },
    "median_latency_ms": { "mean": 2200, "std": 300 }
  }
}
```
`days` covers the last 14 virtual days, oldest first. `baseline` is `null` while learning.

### Change from usual
- `GET /api/insights/change` →
```json
{
  "status": "learning | normal | changed",
  "days_of_data": 14,
  "learning_progress": { "have": 3, "need": 5 },
  "card": null
}
```
When `status = "changed"`, `card` is:
```json
{
  "what_changed_en": ["Missed 2 check-ins in the last 3 days (usually 0).", "Repeated questions 4–5 times a day (usually about 1)."],
  "what_changed_hi": ["Pichhle 3 dinon mein 2 check-in miss hue (aam taur par 0).", "Din mein 4–5 baar sawaal dohraaye (aam taur par 1)."],
  "since": "2026-11-27",
  "based_on_days": 14,
  "next_actions": [ { "label": "Call Mummy", "action": "call_elder" }, { "label": "Open doctor summary", "action": "open_report" } ],
  "unknowns_en": "This may have a simple reason, like a bad night's sleep or a cold.",
  "unknowns_hi": "Iski koi simple wajah bhi ho sakti hai, jaise neend kam aana ya sardi."
}
```

### Voice interpretation
- `POST /api/interpret` body:
```json
{
  "alternatives": [ { "text": "हाँ ले ली", "confidence": 0.82 } ],
  "expected": "yes_no | mood | free | game_words | photo_name | sequence",
  "context": { "prompt": "dose | checkin_ate | checkin_mood | checkin_help | game", "ref_id": 12 }
}
```
→
```json
{
  "intent": "yes | no | mood | unclear | off_topic | repeat | distress | pause",
  "value": "good",
  "confidence": 0.82,
  "flags": ["distress", "pause", "repeat_question:day", "contradiction", "off_topic"],
  "say": "Aaj Ravivaar hai, 29 November."
}
```
`say` is only present when the backend wants the elder screen to speak something specific (repeat-question answers). For `distress`, the backend has **already created the alert** when it returns.

### Answers (idempotent)
- `POST /api/answers` body:
```json
{
  "idempotency_key": "uuid-from-client",
  "prompt": "dose | checkin_ate | checkin_mood | checkin_help",
  "ref_id": 12,
  "state": "heard | confirmed | declined | unclear | no_response",
  "value": "yes",
  "transcript": "हाँ ले ली",
  "latency_ms": 1800,
  "answered_at": "…"
}
```
→ `{ "ok": true, "duplicate": false }` (a repeated key returns `duplicate: true` and changes nothing).

### Distress (button path)
- `POST /api/distress` body `{ "transcript": string | null, "uttered_at": string, "source": "voice" | "button" | "fall" }` (wording per source: see `docs/MOBILE_CONTRACT.md` → Distress) → `{ "alert_id": number, "latency_ms": number }`

### Alerts
- `GET /api/alerts?status=open|acknowledged|handled&severity=…` → `Alert[]` (newest first)
- `POST /api/alerts/{id}/ack` → `Alert`
- `POST /api/alerts/{id}/handle` → `Alert`

### Medicines, settings, contacts, family
- `GET /api/medicines` → `[{ "id": 1, "name": "BP ki dawai", "times": ["09:00", "21:00"], "active": true }]`
- `POST /api/medicines` body `{ "name": string, "times": string[] }` → medicine
- `PUT /api/medicines/{id}` same body → medicine; `DELETE /api/medicines/{id}` → `{ "ok": true }`
- `GET /api/settings` / `PUT /api/settings` →
```json
{ "checkin_times": { "morning": "09:30", "evening": "19:00" },
  "quiet_hours": { "start": "22:30", "end": "06:30" },
  "sensitivity": "low | normal | high",
  "address_term": "Mummy",
  "language": "hi-IN" }
```
- `GET /api/contacts` / `PUT /api/contacts` → `[{ "id": 1, "name": "Rohan Sharma", "relation": "beta", "phone": "+91 90000 00001", "role": "primary | backup" }]`
- `GET /api/family` → `[{ "id": 1, "name": "Rohan", "relation": "beta", "aliases": ["rohan", "beta", "बेटा", "रोहन"], "photo_url": "/api/family/1/photo" }]`
- `POST /api/family/{id}/photo` multipart field `file` → family member
- `GET /api/family/{id}/photo` → image (seed uses generated SVG avatars)

### Voice messages
- `GET /api/messages` → `[{ "id": 1, "from_name": "Rohan", "created_at": "…", "duration_s": 12, "played": false, "audio_url": "/api/messages/1/audio" }]`
- `GET /api/messages/unplayed` → same shape, unplayed only, oldest first
- `POST /api/messages` multipart fields `file` (webm/ogg/mp4 audio), `from_name` → message
- `GET /api/messages/{id}/audio` → audio bytes
- `POST /api/messages/{id}/played` → message

### Games
- `GET /api/games/next` →
```json
{
  "session_id": 41,
  "type": "words | photo | sequence",
  "level": 3,
  "words": [ { "display": "chai", "tts": "chai" } ],
  "filler_question": "Aaj mausam kaisa hai?",
  "photo": { "family_id": 1, "url": "/api/family/1/photo" },
  "sequence": ["ek", "chaar", "saat"]
}
```
Only the fields for that `type` are present.
- `POST /api/games/result` body `{ "session_id": 41, "alternatives": [{ "text": "...", "confidence": 0.7 }] }` →
`{ "correct": 2, "total": 3, "score": 0.67, "praise": "Bahut achha!", "next_level": 3 }`

### Report, audit, health, integrations, outbox
- `GET /api/report` → `{ "range": { "from": "…", "to": "…" }, "elder": Elder, "days": [ /* same as week.days but 14 days */ ], "alerts": Alert[], "summary_en": string, "disclaimer": "This summary supports a conversation with a doctor. It is not a diagnosis." }`
- `GET /api/audit?page=1` → `{ "items": [{ "id": 1, "at": "…", "actor": "system | elder | caregiver", "action": "dose.remind_1", "details": {} }], "page": 1, "pages": 9 }`
- `GET /api/system-health` → `{ "duplicate_reminders": 0, "median_distress_latency_ms": 640, "checkin_valid_rate": 0.93, "unclear_rate": 0.07 }`
- `GET /api/integrations` → `{ "sms": { "configured": false, "label": "SMS: key not set — simulated" }, "sarvam": { "configured": false, "label": "Sarvam: key not set — using browser voice" } }`
- `GET /api/outbox` → `[{ "id": 1, "channel": "sms", "recipient": "+91 90000 00001", "body": "…", "status": "simulated | sent | failed", "created_at": "…" }]`

### Demo controls
- `GET /api/demo/state` → `{ "speed": 1 | 60, "virtual_now": string, "simulate_no_response": boolean }`
- `POST /api/demo/speed` body `{ "speed": 1 | 60 }` → demo state
- `POST /api/demo/trigger/{kind}` where kind is `dose | checkin | game | no_response` → `{ "ok": true }`
  - `dose`: creates a dose for the first active medicine scheduled at virtual now and starts its ladder.
  - `checkin`: creates a check-in at virtual now.
  - `game`: sends a `game` SSE event.
  - `no_response`: sets a one-shot flag; the elder screen ignores the next prompt.
- `POST /api/demo/reseed` → `{ "ok": true }` (wipes and reseeds, see master prompt section 10)

---

## Server-Sent Events

`GET /api/stream?role=elder|caregiver` — `text/event-stream`. Each message has an `event:` name and JSON `data:`.

| event | sent to | data |
|---|---|---|
| `clock` | both, every 5 s (also heartbeat) | `{ "virtual_now": string, "speed": number }` |
| `reminder` | elder | `{ "dose_id": number, "medicine_name": string, "step": "remind_1" \| "remind_2" }` |
| `checkin` | elder | `{ "checkin_id": number, "slot": "morning" \| "evening" }` |
| `game` | elder | `{}` |
| `simulate_no_response` | elder | `{}` |
| `elder_state` | both | `{ "paused": boolean, "device_online": boolean }` |
| `dose_update` | caregiver | `Dose` |
| `checkin_update` | caregiver | `Checkin` |
| `alert` | caregiver | `Alert` (new) |
| `alert_update` | caregiver | `Alert` (changed) |
| `message` | elder | `{ "id": number }` (new caregiver voice message) |
| `insights_update` | caregiver | `{}` (frontend refetches `/api/insights/change` and `/api/week`) |

The backend counts connected `role=elder` streams to decide `device_online`.

**Elder screen duties:** after speaking a reminder, POST `/api/answers` with `state: "heard"`; after interpreting, POST the final state. The backend never assumes the elder heard anything unless told.

---

## Contract change requests
(Append notes here if a shape must change. The integration step reconciles them.)

- ~~Backend integration check on `origin/backend` (2026-11-29): `POST /api/demo/trigger/no_response` sets the persisted `simulate_no_response` clock flag, but no backend code consumes that flag and the stream publishes no `simulate_no_response` event. The frontend supports the event in mock mode only; the real no-response demo behavior remains unavailable until the backend consumes the flag and signals the elder stream (or the contract is revised).~~ **Resolved during integration (2026-11-29):** `POST /api/demo/trigger/no_response` now also publishes `simulate_no_response` `{}` on the elder SSE stream (matching the event table above) and consumes the one-shot flag immediately after, so `GET /api/demo/state` doesn't report it as stuck on. Covered by `backend/tests/test_demo_no_response.py`.
