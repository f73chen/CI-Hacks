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
import threading
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
# The real functions live with the app's Python backend. A saved reading needs only the standard
# library. A note with no saved reading goes to Cohere: run this file with the repo's .venv and
# CO_API_KEY set in the same terminal.
sys.path.insert(0, os.path.join(ROOT, os.pardir, "app", "doctor_backend"))
import config  # noqa: E402
import endpoints  # noqa: E402


def fixture(name):
    return json.load(open(os.path.join(ROOT, "fixtures", name), encoding="utf-8"))


def extract(body):
    """body: {"note": str}. Return {patient, headline, inputs, home_meds, facts} as in fixtures/extract.json."""
    return endpoints.extract(body)


MAX_PDF_PAGES = 4   # Cohere Parse takes 12 to 27 s a page, so a long PDF is cut short and the page says so


def _parse_page(co, image):
    res = co.parse(model=os.environ.get("COHERE_PARSE_MODEL", "parse-v5.0"), document={"type": "image_url", "image_url": image},
                   output_format="markdown", request_options={"timeout_in_seconds": 60})
    if res.finish_reason and str(res.finish_reason).upper().endswith("MAX_TOKENS"):
        raise ValueError("the page was cut short")
    return "\n".join(str(getattr(p.markdown, "content", "") or "") for p in res.pages).strip()


def parse_pdf(body, parse_page=_parse_page):
    """body: {"pages": [one image data URI per PDF page], "text": the PDF's own text layer, read by pdf.js in the page}.
    Return {"text", "by"}: Cohere Parse reads the page images; if it cannot (no key, an error, an empty answer)
    the PDF's own text is returned instead. Either way the doctor sees the text in the note box before it is used."""
    pages, own = (body.get("pages") or [])[:MAX_PDF_PAGES], (body.get("text") or "").strip()
    try:
        import cohere
        co = cohere.ClientV2(api_key=os.environ["CO_API_KEY"].strip(), timeout=60, max_retries=0)
        text = "\n\n".join(parse_page(co, image) for image in pages).strip()
        if not text:
            raise ValueError("nothing was read from the pages")
        return {"text": text, "by": "Cohere Parse"}
    except Exception as e:  # a missing or refused key, a timeout, an empty page
        print(f"Cohere Parse did not read the PDF ({type(e).__name__}); using the PDF's own text", file=sys.stderr)
        if not own:
            raise ValueError("Cohere Parse did not answer and this PDF has no text of its own (a scan?). Paste the note instead.")
        return {"text": own, "by": "the PDF's own text (Cohere Parse did not answer)"}


def predict(body):
    """body: {"inputs": {...}}. Return the risk block as in fixtures/risk.json."""
    return endpoints.predict(body)


def decide(body):
    """body: {"home_meds": [...], "facts": {...}}. Return one decision per medicine, in the shape of
    mockup/logic.js decideMeds.

    The suggestion is the AI's, made from the guideline passages the search finds and checked in
    code (rag/recommend.py). If the index is not built, no model key is set, or the call fails,
    the dose table's own suggestion is returned instead, so the screen always has something."""
    base = endpoints.decide(body)
    if not os.path.exists(os.path.join(INDEX_DIR, "chunks.json")):
        return base
    try:
        import rules
        from rag.recommend import recommend
        return recommend(base, body["home_meds"], body["facts"], _search, rules.band(body["facts"].get("egfr")))
    except Exception as error:
        print(f"AI recommendation skipped ({type(error).__name__}: {str(error)[:120]}); using the dose table", file=sys.stderr)
        return base


def _search(query, k, where=None):
    """Guideline passages for a query: Cohere Embed and Rerank, or word matching over an index built offline."""
    from rag.backends import FakeBackend
    from rag.cite import cite
    offline = json.load(open(os.path.join(INDEX_DIR, "meta.json"), encoding="utf-8")).get("backend") == "fake"
    return cite(query, k=k, index_dir=INDEX_DIR, backend=FakeBackend() if offline else None, where=where)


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
            from rag.backends import FakeBackend, GroqBackend
            from rag.cite import cite
            # An index built offline (RAG_FAKE=1, word matching, no Cohere) is searched the same way.
            offline = json.load(open(os.path.join(INDEX_DIR, "meta.json"), encoding="utf-8")).get("backend") == "fake"
            hits = None
            if offline and os.environ.get("GROQ_API_KEY"):  # temporary: Groq picks among the word-matched passages
                try:
                    hits = cite(query, k=1, index_dir=INDEX_DIR, backend=GroqBackend())
                    print(f"guideline search by Groq: {query[:60]!r} -> {hits[0]['section'] if hits else 'no support'}", file=sys.stderr)
                except Exception as error:
                    print(f"Groq guideline search failed ({error}); using word matching", file=sys.stderr)
            if hits is None:
                hits = cite(query, k=1, index_dir=INDEX_DIR, backend=FakeBackend() if offline else None)
        except Exception as error:  # no key, no network, a timeout: say so in the terminal, keep the screen as it was
            print(f"guideline search skipped: {type(error).__name__}", file=sys.stderr)
            return passage
        _places[query] = (hits[0]["section"], hits[0].get("link") or hits[0]["url"]) if hits else (NO_SUPPORT, None)
    section, url = _places[query]
    return {**passage, "section": section, "url": url}


# ---- shared store (issue D3) --------------------------------------------------------------------
# One plan state for every screen, kept in memory: a nurse tablet and a bedside tablet pointed at
# this server see the same thing. The state has the shape mockup/app.js already uses. Each change
# raises `version`, and screens ask for the state about once a second. Restarting the server clears it.
_lock = threading.Lock()
_store = {"version": 0, "state": {}}
EVENT_TYPES = ("symptom", "call", "cancel_call", "ack", "reading", "nurse_flag", "remove_flag", "seen",
               # the nurse view in app/ (issue #8): bedside actions, patient reports and corrections
               "given", "doctor_alert", "frequency", "symptom_report", "report_ack", "amend")
OBJECT_DETAIL = ("symptom_report", "amend")   # carry a JSON object as `detail`; every other type a short string
CLOCK_STEP = {"call": 2, "ack": 1, "reading": 5, "seen": 0, "report_ack": 0, "amend": 0, "frequency": 0}
NIGHT_STARTERS = ("symptom", "call", "symptom_report")


def _snapshot():
    return json.loads(json.dumps(_store))


def read_state(body=None):
    """-> {"version": int, "state": {...}}. Version 0 means no screen has set anything yet."""
    with _lock:
        return _snapshot()


def patch_state(body):
    """body: {"patch": {...}}. Merges the given fields into the state. Events are append-only:
    a patch may clear them (Reset demo) but never rewrite them; new ones go through add_event()."""
    patch = body.get("patch") if isinstance(body, dict) else None
    if not isinstance(patch, dict) or patch.get("events") not in (None, []):
        raise ValueError("patch must be an object, and it cannot rewrite events")
    with _lock:
        _store["state"].update(patch)
        _store["version"] += 1
        return _snapshot()


def _later(clock, minutes):
    hours, mins = (int(part) for part in clock.split(":"))
    total = hours * 60 + mins + minutes
    return f"{total // 60 % 24:02d}:{total % 60:02d}"


def _valid_time(value):
    """HH:MM on a 24-hour clock, else None."""
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":" or not (value[:2] + value[3:]).isdigit():
        return None
    return value if int(value[:2]) < 24 and int(value[3:]) < 60 else None


def add_event(body):
    """body: {"patient": id, "type": one of EVENT_TYPES, "detail": text, object or null, "at": "HH:MM" (optional)}.

    Appends one event with an `id`, stamped with the demo clock here so two screens cannot disagree
    about the order. `at` is for the demo tool only: it places a sample event in time and leaves the
    clock alone. `symptom_report` carries the patient's report (app/lib/contracts.ts SymptomReport)
    as `detail`. `amend` corrects an earlier event by id and never rewrites it:
    {"detail": {"id": ..., "at": "HH:MM" (optional), "detail": ... (optional), "void": true (optional)}}.
    """
    if not isinstance(body, dict) or body.get("type") not in EVENT_TYPES or not isinstance(body.get("patient"), str):
        raise ValueError("an event needs a patient and a known type")
    kind, detail, at = body["type"], body.get("detail"), _valid_time(body.get("at"))
    if kind in OBJECT_DETAIL:
        if not isinstance(detail, dict) or len(json.dumps(detail)) > 8000:
            raise ValueError(f"{kind} needs an object as detail, under 8 kB")
        if kind == "amend" and not isinstance(detail.get("id"), str):
            raise ValueError("amend needs the id of the event it corrects")
    else:
        detail = None if detail is None else str(detail)[:40]
    with _lock:
        state = _store["state"]
        events = state.get("events", [])
        if kind == "amend" and not any(e.get("id") == detail["id"] for e in events):
            raise ValueError("amend needs the id of an existing event")
        if at is None:
            # Evening until the first bedside event, then the clock jumps to 03:10 and moves a little each time.
            if not state.get("night") and kind in NIGHT_STARTERS:
                state["night"], state["clock"] = True, "03:10"
            else:
                state["clock"] = _later(state.get("clock", "19:40"), CLOCK_STEP.get(kind, 1))
            at = state["clock"]
        state["events"] = events + [{"id": uuid.uuid4().hex[:8], "patient": body["patient"], "type": kind,
                                     "detail": detail, "at": at}]
        _store["version"] += 1
        return _snapshot()


def _signed_plan(state):
    """The signed plan as the nurse and bedside screens may see it. None until the doctor signs.

    Built from the doctor screen's state. It carries the score, the tier and the three facts the
    nurse worklist shows (issue #8), never the reasons or the raw inputs (docs/nurse-handoff.md).
    """
    if not state.get("signedAt") or not state.get("extract"):
        return None
    patient = state["extract"].get("patient", {})
    facts = state["extract"].get("facts") or {}
    risk = state.get("risk") or {}
    tier = risk.get("tier") or "routine"
    picked, doses = state.get("picked") or {}, state.get("doses") or {}
    medicines = []
    for med in state.get("meds") or []:
        action = picked.get(med["key"]) or med.get("action")
        dose = str(doses.get(med["key"]) if doses.get(med["key"]) is not None else med.get("dose_default") or "").strip()
        medicines.append({"key": med["key"], "drug": med["drug"], "cls": med["cls"], "home_dose": med.get("home_dose"),
                          "action": action,
                          "new_dose": f"{dose} {med.get('dose_unit', '')}".strip() if action == "reduce" and dose else None})
    ordered = tier == "high" and state.get("extraChecks", True)
    return {
        "patient": {"id": patient.get("id"), "name": patient.get("name"), "bed": patient.get("bed"), "age": patient.get("age")},
        "tier": tier,
        "risk": {"probability": risk.get("probability"), "tier": tier},
        "facts": {"egfr": facts.get("egfr"), "eating_less": facts.get("eating_less"),
                  "admission_glucose": facts.get("admission_glucose")},
        "signed": {"at": state["signedAt"]},
        "changes_pending": bool(state.get("draft")),
        "medicines": medicines,
        "testing": {"extra_checks": config.EXTRA_CHECK_TIMES[:config.MAX_EXTRA_CHECKS_PER_NIGHT] if ordered else [],
                    "protocol_on": bool(state.get("protocolOn", True))},
        "symptom_card": any(str(m["cls"]).startswith("insulin") or m["cls"] == "sulfonylurea" for m in medicines),
        "events": [e for e in state.get("events", []) if e.get("patient") == patient.get("id")],
    }


def read_plans(body=None):
    """-> {"version", "clock", "plans": [...], "events": [...]}: every signed plan, for a nurse or
    bedside screen. One patient today (the note the doctor read); the shape is a list so more can
    follow. `events` is every event for every patient, so a screen that keeps its own sample
    patients (the nurse view in app/) can show what was posted about them."""
    with _lock:
        state, version = json.loads(json.dumps(_store["state"])), _store["version"]
    plan = _signed_plan(state)
    return {"version": version, "clock": state.get("clock", "19:40"), "plans": [plan] if plan else [],
            "events": state.get("events", [])}


ROUTES = {"/api/extract": extract, "/api/predict": predict, "/api/decide": decide, "/api/explain": explain, "/api/parse": parse_pdf,
          "/api/state": patch_state, "/api/event": add_event}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=os.path.join(ROOT, "mockup"), **kw)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/state":
            return self._json(read_state(), 200)
        if self.path.split("?")[0] == "/api/plans":
            return self._json(read_plans(), 200)
        if self.path.split("?")[0] == "/api/config":   # where the Next.js app (nurse and patient views) runs
            return self._json({"main_app": os.environ.get("MAIN_APP_URL", "http://localhost:3149").rstrip("/")}, 200)
        return super().do_GET()

    def end_headers(self):
        if not self.path.startswith("/api/"):  # page files: always the newest copy, never the browser's old one
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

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
        self._json(out, code)

    def _json(self, out, code):
        data = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        if "/api/state" not in str(args[0] if args else "") and "GET /api/plans" not in str(args[0] if args else ""):  # the once-a-second state check would flood the terminal
            super().log_message(format, *args)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    # HOST=0.0.0.0 lets a tablet or phone on the same network open it, for the nurse and bedside screens.
    host = os.environ.get("HOST", "127.0.0.1")
    print(f"GlycoGuard mock-up on http://localhost:{port}/" + ("  (open to this network)" if host != "127.0.0.1" else ""))
    ThreadingHTTPServer((host, port), Handler).serve_forever()
