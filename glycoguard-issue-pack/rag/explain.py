"""explain(medicine, facts) -> one sentence saying why, tied to the guideline part that supports it.

The action itself comes from the rule table. This module never changes it.
"""
import hashlib
import json
import os
import re

from .backends import CHAT_MODEL, get_backend
from .cite import cite

NO_SUPPORT = "No support found in the four guidelines"
CACHE_FILE = os.getenv("RAG_EXPLAIN_CACHE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "explain_cache.json"))

SYSTEM = (
    "You explain a medicine decision that has ALREADY been made for a hospital patient with diabetes. "
    "Write ONE sentence of at most 30 words saying why this action fits this patient. "
    "Use only the supplied guideline passages and the patient facts. "
    "Do not suggest a different action, a dose, or any other drug. Do not add numbers that are not in the facts. "
    "If the passages do not support the action, reply with exactly: NO_SUPPORT"
)


def _query(medicine, facts):
    if medicine.get("search_text"):
        return medicine["search_text"]
    bits = [medicine.get("drug", ""), medicine.get("cls", "").replace("_", " "), medicine.get("action", "")]
    if facts.get("egfr") is not None and facts["egfr"] < 60:
        bits.append("reduced kidney function eGFR")
    if facts.get("eating_less"):
        bits.append("reduced oral intake")
    if facts.get("acutely_ill"):
        bits.append("acute illness in hospital")
    return " ".join(b for b in bits if b)


def _numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def _source(hit, cited):
    return {"title": hit["title"], "section": hit["section"], "url": hit["url"],
            "passage": hit["passage"], "cited_by_model": cited}


def explain(medicine, facts, backend=None, index_dir=None, use_cache=True):
    """Returns {"why": str, "source": dict or None, "sources": [dict]}."""
    key = hashlib.sha1(json.dumps([medicine.get("drug"), medicine.get("action"), medicine.get("search_text"),
                                   facts, CHAT_MODEL], sort_keys=True, default=str).encode()).hexdigest()
    cache = {}
    if use_cache and os.path.exists(CACHE_FILE):
        cache = json.load(open(CACHE_FILE))
        if key in cache:
            return cache[key]

    backend = backend or get_backend()
    hits = cite(_query(medicine, facts), k=3, backend=backend, index_dir=index_dir)
    fallback = medicine.get("short_reason") or medicine.get("why") or ""
    if not hits:
        result = {"why": NO_SUPPORT, "source": None, "sources": []}
    else:
        docs = [{"id": h["id"], "data": {"title": f"{h['title']}: {h['section']}", "text": h["text"]}} for h in hits]
        user = (f"Decision: {medicine.get('action')} {medicine.get('drug')} "
                f"(home dose {medicine.get('home_dose', 'not stated')}).\nPatient facts: {json.dumps(facts)}")
        text, cited_ids = backend.chat(SYSTEM, user, docs)
        allowed = _numbers(json.dumps(facts) + " " + str(medicine.get("home_dose", "")) + " "
                           + " ".join(h["text"] for h in hits))
        if "NO_SUPPORT" in text:
            result = {"why": NO_SUPPORT, "source": None, "sources": []}
        else:
            if not _numbers(text) <= allowed or len(text.split()) > 45:
                text = fallback or text  # the model added a number or rambled: use the rule's own reason
            cited = [h for h in hits if h["id"] in cited_ids]
            sources = [_source(h, True) for h in cited] or [_source(hits[0], False)]
            result = {"why": text, "source": sources[0], "sources": sources}

    if use_cache:
        cache[key] = result
        json.dump(cache, open(CACHE_FILE, "w"), ensure_ascii=False, indent=1)
    return result
