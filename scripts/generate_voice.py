#!/usr/bin/env python3
"""Pre-render the elder's fixed Devanagari lines to MP3 via Sarvam Bulbul TTS.

Reads SARVAM_API_KEY from the environment only (never logs or returns it).
Skips any line whose MP3 already exists. Writes frontend/public/voice/manifest.json
mapping a line's hash to its MP3 path, consumed by frontend/src/voice/tts.ts.
"""
import base64
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "frontend" / "public" / "voice"
MANIFEST_PATH = OUT_DIR / "manifest.json"

ADDRESS = "मम्मी"
MEDICINES = ["BP ki dawai", "Sugar ki dawai"]

REPROMPTS = [
    "दवाई ले ली? हाँ या नहीं?",
    "खाना खा लिया? हाँ या नहीं?",
    "आज मन अच्छा, ठीक या उदास है?",
    "कुछ मदद चाहिए? हाँ या नहीं?",
]


def dose(address: str, medicine: str) -> str:
    return f"{address}, {medicine} का समय हो गया है। ले लीजिए और हाँ बोलिए।"


def unclear(reprompt: str) -> str:
    return f"माफ़ कीजिए, मैं समझ नहीं पाई। {reprompt}"


def ate(address: str) -> str:
    return f"नमस्ते {address}, आपने खाना खा लिया?"


LINES = {}
for medicine in MEDICINES:
    LINES[f"dose:{medicine}"] = dose(ADDRESS, medicine)
for reprompt in REPROMPTS:
    LINES[f"reprompt:{reprompt}"] = reprompt
    LINES[f"unclear:{reprompt}"] = unclear(reprompt)
LINES.update(
    {
        "confirm": "अच्छा, आपने दवाई ले ली। शुक्रिया।",
        "yes": "शुक्रिया, मैंने नोट कर लिया।",
        "no": "कोई बात नहीं, मैं रोहन को बता देती हूँ।",
        "distress": "मैं अभी रोहन को बुला रही हूँ। आप शांत रहिए।",
        "pause": "ठीक है, मैं चुप हूँ। जब चाहें बटन दबाइए।",
        "checkin.ate": ate(ADDRESS),
        "checkin.mood": "आज मन कैसा है?",
        "checkin.help": "कुछ मदद चाहिए?",
        "checkin.done": "ठीक है, मैं बाद में फिर बात करूँगी।",
        "game.praise": "बहुत अच्छा!",
        "game.end": "कोई बात नहीं, कल फिर खेलेंगे।",
        "mood.good": "अच्छा, मैंने नोट कर लिया।",
        "mood.okay": "ठीक है, मैंने नोट कर लिया।",
        "mood.low": "मैंने नोट कर लिया।",
    }
)


def line_hash(text: str) -> str:
    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()[:16]


def synthesize(text: str) -> bytes:
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise RuntimeError("SARVAM_API_KEY not set in environment")
    body = json.dumps(
        {
            "text": text,
            "language_code": "hi-IN",
            "model": "bulbul:v3",
            "speaker": "priya",
            "pace": 0.9,
            "output_audio_codec": "mp3",
            "speech_sample_rate": 22050,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.sarvam.ai/text-to-speech",
        data=body,
        method="POST",
        headers={
            "api-subscription-key": api_key,
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    audios = payload.get("audios") or []
    if not audios:
        raise RuntimeError("Sarvam response had no audio")
    return base64.b64decode(audios[0])


def main() -> int:
    if not os.environ.get("SARVAM_API_KEY"):
        print("SARVAM_API_KEY not set; skipping voice generation.")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {}
    if MANIFEST_PATH.exists():
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    created, skipped, failed = 0, 0, 0
    for label, text in LINES.items():
        h = line_hash(text)
        dest = OUT_DIR / f"{h}.mp3"
        manifest[h] = f"voice/{h}.mp3"
        if dest.exists():
            skipped += 1
            continue
        try:
            audio = synthesize(text)
            dest.write_bytes(audio)
            created += 1
            print(f"generated {label} -> {dest.name}")
        except (urllib.error.URLError, urllib.error.HTTPError, RuntimeError) as exc:
            failed += 1
            print(f"failed {label}: {exc}", file=sys.stderr)
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"done. created={created} skipped={skipped} failed={failed}")
    return 1 if failed and not created else 0


if __name__ == "__main__":
    raise SystemExit(main())
