"""A stand-in for the Cohere call behind extract_note(), using Groq's hosted models. Temporary.

Used only while GROQ_API_KEY is set (see extract.py). It sends the same instructions as
extract_llm.py and asks for the same JSON shape, and extract.py checks every item against the
note in the same way. Standard library only: Groq's chat endpoint takes a plain HTTPS request.

The challenge asks for a system powered by Cohere, so switch back before judging: unset
GROQ_API_KEY and set CO_API_KEY. The same data rule applies here as for Cohere: only the
organizers' synthetic notes or made-up text, never anything from HDN.

The default model is the largest chat model the team's key listed on Dec 11. Set GROQ_MODEL to
use another; if the name is wrong, the error lists the ones the key can use. JSON mode is used with the shape written
into the instructions, because not every Groq model accepts a strict schema.
"""
import json
import os
import socket
import urllib.error
import urllib.request

from extract_llm import SCHEMA, SYSTEM
from model import Unavailable

MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
URL = os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1") + "/chat/completions"


def _models(key, timeout):
    """The model names this key can use, for the error message. Empty if Groq will not say."""
    request = urllib.request.Request(URL.rsplit("/chat/", 1)[0] + "/models", headers={
        "Authorization": f"Bearer {key}", "User-Agent": "glycoguard-demo"})
    try:
        with urllib.request.urlopen(request, timeout=min(timeout, 10)) as response:
            return sorted(m["id"] for m in json.load(response).get("data", []))
    except Exception:
        return []


def ask_groq(note, timeout):
    """One structured-output call. Returns the parsed JSON. Raises TimeoutError, Unavailable or ValueError."""
    key = (os.environ.get("GROQ_API_KEY") or "").strip()
    if not key:
        raise Unavailable("GROQ_API_KEY is not set on this server.")
    body = {"model": MODEL,
            "messages": [{"role": "system", "content": SYSTEM + "\nThe JSON must follow this JSON schema exactly:\n"
                          + json.dumps(SCHEMA)},
                         {"role": "user", "content": "Admission note:\n\n" + note}],
            "response_format": {"type": "json_object"}}
    request = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        "User-Agent": "glycoguard-demo"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            answer = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise Unavailable("Groq rejected GROQ_API_KEY.") from None
        if error.code == 429:
            raise Unavailable("Groq rate limit reached. Try again shortly.") from None
        if error.code == 404:
            names = _models(key, timeout)
            raise Unavailable(f"Groq has no model called {MODEL}. Set GROQ_MODEL to one your key can use"
                              + (": " + ", ".join(names) if names else "") + ".") from None
        raise ValueError(f"Groq returned HTTP {error.code}") from None
    except (socket.timeout, TimeoutError):
        raise TimeoutError from None
    except urllib.error.URLError:
        raise Unavailable("Groq could not be reached.") from None
    choice = answer["choices"][0]
    if choice.get("finish_reason") != "stop":
        raise ValueError("incomplete answer")
    return json.loads(choice["message"]["content"])
