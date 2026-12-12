# Mac A · Codex — Make the frontend an Android-ready Capacitor app

You are one of three agents. Claude Code (same Mac) owns the backend and writes `docs/MOBILE_CONTRACT.md`. Another Claude Code on a second Mac owns `frontend/android/` and runs Android Studio. Read `ANDROID_MVP_PLAN.md` fully first, then `docs/MOBILE_CONTRACT.md` once it is pushed (`git fetch origin mob-backend` and `git show origin/mob-backend:docs/MOBILE_CONTRACT.md`).

## Rules
- Work only on branch `mob-frontend` (created from `finale`). Never touch `main`.
- You own ONLY `frontend/` **except `frontend/android/`** (never create, edit or delete anything in it; never run `npx cap add android`).
- `npm run build` must pass with zero errors before every commit. The web version must keep working exactly as before in a normal browser.
- Commit after each step, `git push -u origin mob-frontend`, and give a 3-line summary.

## Step 1 — Capacitor setup (JS side only)
- Install the latest stable `@capacitor/core` and `@capacitor/cli` (check with `npm view @capacitor/core version`) and plugin versions that match its major: `@capacitor/local-notifications`, `@capacitor/app`, `@capacitor/network`, `@capacitor/preferences`, `@capacitor/splash-screen`, `@capacitor/status-bar`, `@capacitor/haptics`, `@capacitor/push-notifications`, `@capgo/capacitor-speech-recognition`, `@capacitor-community/text-to-speech`, `@capacitor-community/native-audio`, `@capacitor-community/keep-awake`. If a plugin has no version for that Capacitor major, tell me instead of forcing it.
- `capacitor.config.ts`: appId `org.smritisaathi.app`, appName `Smriti Saathi`, webDir `dist`, `server.androidScheme: "https"`, splash screen kept until the app says it is ready.
- Commit `package-lock.json`.

## Step 2 — Platform layer
Create `src/platform/` with one interface and two implementations, chosen at runtime with `Capacitor.isNativePlatform()`:
- `speech.listen({lang, timeoutMs})` → alternatives with confidence (native: Capgo plugin with `language: 'hi-IN'`, `maxResults: 5`, `popup: false`; web: current recogniser).
- `voice.speak(text)` and `voice.playClip(hash)` (native: native-audio for bundled clips, preloaded; text-to-speech plugin with `lang: 'hi-IN'`, rate 0.9 for dynamic lines; web: current code).
- `voice.stopAll()` used by the shared conversation controller.
- `reminders.syncSchedule(schedule)` → cancels and reschedules local notifications from `/api/schedule`, exact alarms, `allowWhileIdle`, channel `smriti_reminders` (importance high) whose sound name is `reminder_voice`; action type with buttons "Le li" (confirm) and "Baad mein" (snooze 10 min). On action: post the answer with an idempotency key; queue it if offline.
- `reminders.onOpen(handler)` → tapping a notification opens that dose's conversation.
- `device.keepAwake(on)`, `device.call(phone)` (tel: link), `net.onChange()`.
- `storage` via Preferences for the server URL, device token and role.
Move every existing direct use of Web Speech, `speechSynthesis`, `Audio` or `localStorage` behind this layer.

## Step 3 — First-run and pairing UI
- Screens: choose role (Elder device / Family member) → server URL (prefilled for demo, editable) → pairing code (elder) or login/register then "show pairing code" (family) → permissions explained in simple Hindi and English (mic, notifications, exact alarms; detect and explain if exact alarms are off) → done.
- Home mode first-run wizard for the family: elder name and address term, medicines and times, check-in times, contacts, quiet hours, consent.
- All API calls use the stored server URL and send the device token; SSE passes the token as a query parameter.

## Step 4 — Mobile polish and performance
- Phone layouts for every caregiver screen; elder screen portrait, safe areas, huge touch targets.
- Splash hidden only when the first screen is ready; no blank flashes.
- Animations only on `transform`/`opacity`; respect reduced motion; remove anything that causes jank on scroll.
- Keep main bundle small; check `npm run build` output and lazy-load anything heavy.
- A small "Demo mode" switch in family Settings (only when the server reports demo mode) for the 60× clock and reseed.

## Step 5 — P1 (only after Steps 1–4 work)
- Daily summary card on the family Today tab.
- Push registration when available (skip silently when Firebase is not configured).
- Optional server STT: if `/api/stt` is available, record with native audio and send it when the native recogniser's best confidence is low.

## Step 6 — Tests
- Playwright end-to-end tests on the web build with a fake speech provider injected through the platform layer: confirm, silence → escalation, distress, pause and resume, overlapping triggers, reload mid-conversation, offline then online.

## Done when
Web build and Playwright tests pass, the platform layer is used everywhere, and the branch is pushed. Then write in your summary exactly which Android-side settings Mac B must add (permissions, sound file name, channel ID, icons), so they can be copied into Mac B's checklist.
