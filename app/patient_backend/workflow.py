"""Entry point for the patient report: `workflow.py process|match|transcribe demo|live`.

process reads report JSON on stdin and translates and matches it after sending. match reads the same JSON
for English speech and matches it quickly, so the patient sees cards ticked before sending.
transcribe reads WAV bytes on stdin.
Both print one JSON object: the result, or {"error": "..."} with a message that's safe to show.
"""
import json
import sys

import demo
from checks import clean_matches, has_devanagari
from symptoms import IDS

MAX_TEXT = 1000
MAX_AUDIO = 2_000_000
DEMO_NOTE = "Offline demo: a fixed example, not a live AI result."


def validate(payload):
    """Return (text, language, reporter, tapped) or raise ValueError."""
    if not isinstance(payload, dict):
        raise ValueError
    text, language = payload.get("text"), payload.get("language")
    reporter, tapped = payload.get("reporter"), payload.get("tapped")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
        raise ValueError
    if language not in ("en", "hi") or reporter not in ("patient", "family", None):
        raise ValueError
    if not isinstance(tapped, list) or len(tapped) > len(IDS) or any(t not in IDS for t in tapped):
        raise ValueError
    return text.strip(), language, reporter, set(tapped)


def process(payload, mode, co=None):
    text, language, reporter, tapped = validate(payload)
    notes = []
    if mode == "demo":
        known = demo.lookup(text)
        if known is None:
            return {"error": "Offline demo only has results for the demo messages. Choose Live in Admin."}
        english = known["english"]
        matched, other = clean_matches(known, english, tapped)
        return {"english": english, "matched": matched, "other": other, "notes": [DEMO_NOTE]}

    from steps import client, match, translate

    co = co or client()
    if language == "hi" or has_devanagari(text):
        english, alternatives = translate(co, text)
        if alternatives:
            readings = " / ".join(f"“{a}”" for a in alternatives)
            notes.append(f"Translations of the Hindi didn't agree. Other readings: {readings}. "
                         "Check the meaning with the patient.")
    else:
        english = text
    matched, other = match(co, english, reporter, tapped)
    return {"english": english, "matched": matched, "other": other, "notes": notes}


def match_words(payload, mode, co=None):
    """Tick cards from English speech before sending. Speech is English only, so Hindi is refused."""
    text, language, reporter, tapped = validate(payload)
    if language != "en" or has_devanagari(text):
        raise ValueError
    if mode == "demo":
        known = demo.lookup(text)
        if known is None:
            return {"error": "Offline demo only has results for the demo messages. Choose Live in Admin."}
        matched, other = clean_matches(known, text, tapped)
        return {"matched": matched, "other": other, "notes": [DEMO_NOTE]}
    from steps import client, match

    matched, other = match(co or client(), text, reporter, tapped, fast=True)
    return {"matched": matched, "other": other, "notes": []}


def transcribe(audio, mode, co=None):
    if not audio or len(audio) > MAX_AUDIO or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        raise ValueError
    if mode == "demo":
        return {"text": demo.TRANSCRIPT, "notes": [DEMO_NOTE]}
    from steps import client, transcribe as live_transcribe

    text = live_transcribe(co or client(), audio)
    if not text:
        return {"error": "No speech was heard. Try again, or type instead."}
    return {"text": text, "notes": []}


def main():
    args = sys.argv[1:]
    if len(args) != 2 or args[0] not in ("process", "match", "transcribe") or args[1] not in ("demo", "live"):
        return 2
    from steps import Unavailable

    try:
        if args[0] in ("process", "match"):
            step = process if args[0] == "process" else match_words
            result = step(json.loads(sys.stdin.buffer.read().decode("utf-8")), args[1])
        else:
            result = transcribe(sys.stdin.buffer.read(), args[1])
    except Unavailable as error:
        result = {"error": str(error)}
    except (ValueError, RecursionError, UnicodeDecodeError):
        result = {"error": "The report or recording wasn't valid."}
    except Exception:
        # Exception strings can hold request data, so none are shown.
        result = {"error": "The patient AI step is unavailable. Check the Cohere key, models, and network."}
    print(json.dumps(result, ensure_ascii=True), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
