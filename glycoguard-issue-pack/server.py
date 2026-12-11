"""Serves the mock-up and the four endpoints it calls. Standard library only.

    python server.py            then open http://localhost:8000/

Each endpoint returns sample data today. Replace the body of one function at a time with the real
thing, then flip the matching flag in mockup/api.js (Api.LIVE) to true:

    STEP 1  extract()  -> Cohere reads the note               issue C1   DONE: app/doctor_backend/endpoints.py
    STEP 2  predict()  -> the bedside model                   issues M2, M3   DONE: app/doctor_backend/predict.py
    STEP 3  decide()   -> the rule table                      issue D1   DONE: app/doctor_backend/rules.py
    STEP 4  explain()  -> guideline passages                  issues C2, C3   DONE below, once the index is built:
                                                              python -m rag.build_index   (needs CO_API_KEY)
"""
import json
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
# The real functions live with the app's Python backend. A saved reading needs only the standard
# library. A note with no saved reading goes to Cohere: run this file with the repo's .venv and
# CO_API_KEY set in the same terminal.
sys.path.insert(0, os.path.join(ROOT, os.pardir, "app", "doctor_backend"))
import endpoints  # noqa: E402


def fixture(name):
    return json.load(open(os.path.join(ROOT, "fixtures", name), encoding="utf-8"))


def extract(body):
    """body: {"note": str}. Return {patient, headline, inputs, home_meds, facts} as in fixtures/extract.json."""
    return endpoints.extract(body)


def predict(body):
    """body: {"inputs": {...}}. Return the risk block as in fixtures/risk.json."""
    return endpoints.predict(body)


def decide(body):
    """body: {"home_meds": [...], "facts": {...}, "answers": {...}}. Return the list mockup/logic.js decideMeds returns."""
    return endpoints.decide(body)


def explain(body):
    """body: {"medicine": {...}, "facts": {...}}. Return [{source, text, section, url}] for this medicine."""
    return [_placed(passage) for passage in body["medicine"]["passages"]]


NO_SUPPORT = "No support found in the four guidelines"
INDEX_DIR = os.path.join(ROOT, "rag", "index")
_places = {}  # search text -> (section, url), so each rule is looked up once


def _placed(passage):
    """Adds where a rule's passage sits in the guideline: the part of the chapter, and a link.

    A table cell carries its own place. A rule from the text is found again with Cohere Embed and
    Rerank over the four chapters (rag/). The rule's own words and its action never change here.
    Until the index is built, or if Cohere cannot be reached, the passage goes back as it came.
    """
    query = passage.get("search")
    if passage.get("url") or not query or not os.path.exists(os.path.join(INDEX_DIR, "chunks.json")):
        return passage
    if query not in _places:
        try:
            from rag.backends import FakeBackend
            from rag.cite import cite
            # An index built offline (RAG_FAKE=1, word matching, no Cohere) is searched the same way.
            offline = json.load(open(os.path.join(INDEX_DIR, "meta.json"), encoding="utf-8")).get("backend") == "fake"
            hits = cite(query, k=1, index_dir=INDEX_DIR, backend=FakeBackend() if offline else None)
        except Exception as error:  # no key, no network, a timeout: say so in the terminal, keep the screen as it was
            print(f"guideline search skipped: {type(error).__name__}", file=sys.stderr)
            return passage
        _places[query] = (hits[0]["section"], hits[0]["url"]) if hits else (NO_SUPPORT, None)
    section, url = _places[query]
    return {**passage, "section": section, "url": url}


ROUTES = {"/api/extract": extract, "/api/predict": predict, "/api/decide": decide, "/api/explain": explain}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=os.path.join(ROOT, "mockup"), **kw)

    def do_POST(self):
        fn = ROUTES.get(self.path)
        if not fn:
            return self.send_error(404)
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
            out, code = fn(body), 200
        except NotImplementedError as e:
            out, code = {"error": str(e)}, 501
        except Exception as e:  # show the reason on the page's console instead of a silent failure
            out, code = {"error": repr(e)}, 500
        data = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"GlycoGuard mock-up on http://localhost:{port}/")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
