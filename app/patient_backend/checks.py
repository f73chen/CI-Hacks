"""Checks in code on what the models return: quotes must be in the text, and translations must agree."""
import re

from symptoms import IDS

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
CONTRACTIONS = [("can't", "can not"), ("won't", "will not"), ("n't", " not"), ("'m", " am"), ("'re", " are"),
                ("'s", " is"), ("'ve", " have"), ("'ll", " will"), ("'d", " would")]
FILLER = {"i", "am", "is", "are", "was", "were", "be", "been", "a", "an", "the", "and", "or", "to", "my", "me",
          "of", "it", "have", "has", "had", "just", "so", "very", "really", "feel", "feeling", "felt", "bit",
          "little", "some", "lot", "slight", "slightly", "getting", "get", "now", "also", "too", "her", "his",
          "she", "he", "with", "in", "on", "at"}


def normalize(text):
    text = text.lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", text).strip()


def quote_in_text(quote, text):
    """True when the quote appears in the text, ignoring case, spacing, and outer punctuation."""
    if not isinstance(quote, str):
        return False
    core = normalize(quote).strip(" .,!?;:\"'()")
    return bool(core) and core in normalize(text)


def has_devanagari(text):
    return bool(DEVANAGARI.search(text))


def content_words(text):
    text = normalize(text)
    for short, long in CONTRACTIONS:
        text = text.replace(short, long)
    words = set()
    for word in re.findall(r"[a-z]+", text):
        if word in FILLER or (len(word) < 3 and word != "no"):
            continue
        for suffix in ("ing", "ed", "es", "s"):
            if len(word) > 4 and word.endswith(suffix):
                word = word[: -len(suffix)]
                break
        words.add(word)
    return words


def same_meaning(first, second):
    """A rough check that two English readings say the same thing. Negations count as content."""
    a, b = content_words(first), content_words(second)
    if not a and not b:
        return True
    return len(a & b) / len(a | b) >= 0.6


def pick_translation(readings):
    """Return (reading, alternatives). Takes the first reading that another reading agrees with.

    When no two readings agree, it returns the first reading and the others as alternatives,
    so the nurse can see that the translation is uncertain.
    """
    readings = [r.strip() for r in readings if isinstance(r, str) and r.strip() and not has_devanagari(r)]
    if not readings:
        return None, []
    if len(readings) == 1:
        return readings[0], []
    for i, reading in enumerate(readings):
        if any(same_meaning(reading, other) for j, other in enumerate(readings) if j != i):
            return reading, []
    alternatives = []
    for reading in readings[1:]:
        if normalize(reading) not in {normalize(a) for a in alternatives}:
            alternatives.append(reading)
    return readings[0], alternatives


def clean_matches(result, text, tapped):
    """Keep only valid symptom IDs whose quotes are really in the text, once each.

    The model never sees the taps. Code sets alsoTapped, so a tapped card keeps "tapped" as its source.
    """
    if not isinstance(result, dict):
        raise ValueError("Matching output must be an object.")
    matched, seen = [], set()
    for item in result.get("matched", []) if isinstance(result.get("matched"), list) else []:
        if not isinstance(item, dict):
            continue
        symptom, quote = item.get("symptom"), item.get("quote")
        if symptom in IDS and symptom not in seen and quote_in_text(quote, text):
            seen.add(symptom)
            matched.append({"symptom": symptom, "quote": quote.strip(), "alsoTapped": symptom in tapped})
    other, quotes = [], set()
    for item in result.get("other", []) if isinstance(result.get("other"), list) else []:
        quote = item.get("quote") if isinstance(item, dict) else None
        if quote_in_text(quote, text) and normalize(quote) not in quotes:
            quotes.add(normalize(quote))
            other.append({"quote": quote.strip()})
    return matched[:15], other[:10]
