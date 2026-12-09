"""Check your Cohere key against the hackathon models.

Checks chat, fast chat, embed, rerank, and (optionally) translation, and
prints OK or FAIL with the response time. It doesn't test Parse or
Transcribe. Each check sends one small request (embed sends two, one per
input type), and a rate-limited request is retried at most twice.

    python scripts/smoke_test.py
    python scripts/smoke_test.py --skip-translate

Every team at the event shares the embed and rerank limits, so run it once
instead of in a loop. The key comes from the CO_API_KEY environment variable
and is never printed.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

try:
    import cohere
    import httpx
    from cohere.core.api_error import ApiError
except ImportError:
    sys.exit("The cohere package isn't installed here. Activate the repo's .venv, "
             "or run: pip install -r requirements.txt")

# Model IDs from the hackathon handbook, section 5.1.
CHAT_MODEL = "command-a-plus-05-2026"
FAST_CHAT_MODEL = "north-internal-experimental"
EMBED_MODEL = "embed-v5.0-pro"
RERANK_MODEL = "rerank-v5.0-pro"
TRANSLATE_MODEL = "north-small-translate-1.0"

TIMEOUT_S = 60  # the SDK's default is 300 s
MAX_ATTEMPTS = 3  # retries on HTTP 429 wait 2 s, then 4 s

HTTP_REASONS = {
    400: "bad request (check the model ID or parameters)",
    401: "key rejected (check CO_API_KEY)",
    403: "this key can't use this model",
    404: "model not found (check the model ID)",
    422: "request rejected (check the parameters)",
    429: "rate limited (the limits are shared across the event)",
}

NO_KEY_HELP = (
    "CO_API_KEY isn't set in this terminal. Set it here and run again:\n"
    '  export CO_API_KEY="your-key"     (macOS or Linux)\n'
    '  $env:CO_API_KEY="your-key"       (Windows PowerShell)\n'
    "To keep it for new terminals, add the export line to your shell profile,\n"
    'or on Windows run: setx CO_API_KEY "your-key"'
)


def shorten(text: str, width: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: width - 3] + "..."


def answer_text(message) -> tuple[str, int]:
    """Return the reply's text blocks, and how many thinking blocks it had."""
    blocks = message.content or []
    text = "\n".join(b.text for b in blocks if b.type == "text").strip()
    thinking = sum(1 for b in blocks if b.type == "thinking")
    return text, thinking


def check_chat(co: cohere.ClientV2, model: str) -> str:
    res = co.chat(
        model=model,
        messages=[{"role": "user", "content": "Reply with OK if you can read this."}],
    )
    text, thinking = answer_text(res.message)
    if not text:
        raise RuntimeError("the reply had no text block")
    note = f'replied "{shorten(text, 30)}"'
    if thinking:
        note += f" after {thinking} thinking block(s)"
    return note


def check_embed(co: cohere.ClientV2, input_type: str) -> str:
    texts = ["A short fictional test sentence."]
    if input_type == "search_document":
        texts.append("Another short fictional sentence.")
    res = co.embed(
        model=EMBED_MODEL, texts=texts, input_type=input_type, embedding_types=["float"]
    )
    vectors = res.embeddings.float_ or []
    if len(vectors) != len(texts):
        raise RuntimeError(f"expected {len(texts)} vectors, got {len(vectors)}")
    return f"{len(vectors)} vector(s) of {len(vectors[0])} dimensions"


def check_rerank(co: cohere.ClientV2) -> str:
    docs = [
        "Insulin lowers blood sugar.",
        "Toronto is the capital of Ontario.",
        "Troponin is a marker of heart muscle injury.",
    ]
    res = co.rerank(
        model=RERANK_MODEL,
        query="What does a troponin test measure?",
        documents=docs,
        top_n=3,
    )
    order = [r.index for r in res.results]
    if not order:
        raise RuntimeError("no results")
    return f'order {order}, top: "{shorten(docs[order[0]], 30)}"'


def check_translate(co: cohere.ClientV2) -> str:
    res = co.chat(
        model=TRANSLATE_MODEL,
        messages=[{
            "role": "user",
            "content": "Translate everything that follows into French: Please rest and drink water today.",
        }],
    )
    text, _ = answer_text(res.message)
    if not text:
        raise RuntimeError("the reply had no text block")
    return f'"{shorten(text, 40)}"'


def describe(err: Exception, key: str) -> str:
    """Explain a failure without printing the request, its headers, or the key."""
    if isinstance(err, ApiError):
        code = err.status_code
        reason = HTTP_REASONS.get(code) or ("server error" if code and code >= 500 else "API error")
        return f"HTTP {code}: {reason}"
    if isinstance(err, httpx.TimeoutException):
        return f"no answer within {TIMEOUT_S} s"
    if isinstance(err, httpx.LocalProtocolError):
        return "the request couldn't be sent (check CO_API_KEY for stray characters)"
    if isinstance(err, httpx.TransportError):
        return "network error (check your connection)"
    message = str(err).replace(key, "<key>") if key else str(err)
    return f"{type(err).__name__}: {shorten(message, 60)}"


def run(name: str, model: str, key: str, check, *args) -> dict:
    """Run one check. Retries only on HTTP 429, with exponential backoff."""
    attempt = 0
    while True:
        attempt += 1
        start = time.perf_counter()
        try:
            note, ok = check(*args), True
        except ApiError as err:
            # TooManyRequestsError is an ApiError with status 429. A 429 whose body
            # isn't JSON arrives as a plain ApiError, so check the status code.
            if err.status_code == 429 and attempt < MAX_ATTEMPTS:
                time.sleep(2 ** attempt)
                continue
            note, ok = describe(err, key), False
        except Exception as err:  # report any other failure and move on to the next check
            note, ok = describe(err, key), False
        seconds = time.perf_counter() - start
        return {"name": name, "model": model, "ok": ok, "seconds": seconds,
                "attempts": attempt, "note": note}


def print_row(r: dict) -> None:
    status = "OK" if r["ok"] else "FAIL"
    tries = f" ({r['attempts']} tries)" if r["attempts"] > 1 else ""
    print(f"{r['name']:<21} {r['model']:<28} {status:<6} {r['seconds']:6.2f} s{tries}  {r['note']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Check your Cohere key against the hackathon models.")
    parser.add_argument("--skip-translate", action="store_true",
                        help="skip the optional translation check")
    args = parser.parse_args()

    # Read the key once and pass it to the client, so the check and the SDK use the same value.
    key = os.getenv("CO_API_KEY") or os.getenv("COHERE_API_KEY") or ""
    if not key.strip():
        print(NO_KEY_HELP)
        return 1
    if key != key.strip():
        print("CO_API_KEY starts or ends with a space or line break. Set it again without one.")
        return 1

    version = getattr(cohere, "__version__", "unknown")
    try:
        too_old = int(version.split(".")[0]) < 7
    except ValueError:
        too_old = True
    if too_old:
        print(f"cohere {version} is too old for this script. Activate the repo's .venv, "
              "or run: pip install -r requirements.txt")
        return 1

    # Our own timeout and 429 retries, so the times shown aren't hiding SDK retries.
    co = cohere.ClientV2(api_key=key, timeout=TIMEOUT_S, max_retries=0)
    print(f"cohere {version}, Python {sys.version.split()[0]}\n")
    print(f"{'Check':<21} {'Model':<28} {'Result':<6} {'Time':>8}  Note")

    checks = [
        ("chat", CHAT_MODEL, check_chat, co, CHAT_MODEL),
        ("fast chat", FAST_CHAT_MODEL, check_chat, co, FAST_CHAT_MODEL),
        ("embed (document)", EMBED_MODEL, check_embed, co, "search_document"),
        ("embed (query)", EMBED_MODEL, check_embed, co, "search_query"),
        ("rerank", RERANK_MODEL, check_rerank, co),
    ]
    if not args.skip_translate:
        checks.append(("translate (optional)", TRANSLATE_MODEL, check_translate, co))

    failed_required = 0
    for name, model, check, *check_args in checks:
        result = run(name, model, key, check, *check_args)
        print_row(result)
        if not result["ok"] and not name.endswith("(optional)"):
            failed_required += 1

    print()
    if failed_required:
        print(f"{failed_required} required check(s) failed.")
        return 1
    print("All required checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
