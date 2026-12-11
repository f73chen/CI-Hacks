"""Runs without a Cohere key or internet: RAG_FAKE word-overlap backend and made-up sample text."""
import os
import tempfile

os.environ["RAG_FAKE"] = "1"

from rag.backends import FakeBackend
from rag.build_index import build
from rag.cite import cite
from rag.explain import NO_SUPPORT, explain
from rag.ingest import chunk, sections_from_html, sections_from_text

SAMPLE_HTML = """
<html><body><nav>Menu Home About</nav><main>
<h1>Sample hospital chapter</h1>
<h2>Glucose monitoring</h2>
<p>This made-up paragraph says bedside glucose monitoring happens before meals and at bedtime for people who are eating in hospital, and more often when they are not eating.</p>
<h2>Medicines in hospital</h2>
<h3>Kidney function</h3>
<p>This made-up paragraph says metformin should be paused when kidney function is very low or during acute kidney injury, because the drug is cleared by the kidneys.</p>
<h2>Recommendations</h2>
<ol><li>This made-up recommendation says a low glucose reading should prompt a review of the insulin dose unless there is an obvious cause such as a missed meal.</li>
<li>This made-up recommendation says hospitals should have a nurse-led protocol for treating a low glucose reading promptly.</li></ol>
<h2>References</h2><p>Someone A, Someone B. A made-up reference that must never be indexed because it is only a citation list entry.</p>
</main></body></html>
"""
SRC = {"id": "sample", "title": "Sample chapter", "url": "https://example.org/sample"}


def _index():
    d = tempfile.mkdtemp()
    chunks = chunk(SRC, sections_from_html(SAMPLE_HTML))
    build(chunks=chunks, backend=FakeBackend(), index_dir=d)
    return d, chunks


def test_sections_keep_their_headings_and_skip_references():
    d, chunks = _index()
    labels = [c["section"] for c in chunks]
    assert "Medicines in hospital > Kidney function" in labels
    assert "Recommendations" in labels
    assert not any("References" in l for l in labels)
    assert not any("Menu Home" in c["text"] for c in chunks)
    assert any(c["text"].startswith("1. ") for c in chunks if c["section"] == "Recommendations")


def test_cite_finds_the_right_part():
    d, _ = _index()
    hits = cite("metformin kidney function acute kidney injury", k=1, backend=FakeBackend(), index_dir=d)
    assert hits and hits[0]["section"] == "Medicines in hospital > Kidney function"
    assert "metformin" in hits[0]["passage"].lower()
    assert hits[0]["url"] == SRC["url"]


def test_cite_returns_nothing_for_nonsense():
    d, _ = _index()
    assert cite("best pizza toronto downtown", k=2, backend=FakeBackend(), index_dir=d) == []


def test_explain_gives_sentence_and_part():
    d, _ = _index()
    med = {"drug": "Metformin", "cls": "metformin", "action": "hold", "home_dose": "500 mg twice daily",
           "search_text": "metformin kidney function acute kidney injury", "short_reason": "Kidney function too low"}
    out = explain(med, {"egfr": 19, "aki": True}, backend=FakeBackend(), index_dir=d, use_cache=False)
    assert out["source"]["section"] == "Medicines in hospital > Kidney function"
    assert out["why"] and out["why"] != NO_SUPPORT


def test_explain_says_no_support_when_nothing_is_found():
    d, _ = _index()
    med = {"drug": "Pizza", "action": "continue", "search_text": "best pizza toronto downtown"}
    out = explain(med, {}, backend=FakeBackend(), index_dir=d, use_cache=False)
    assert out == {"why": NO_SUPPORT, "source": None, "sources": []}


def test_invented_number_falls_back_to_rule_reason():
    d, _ = _index()

    class Inventing(FakeBackend):
        def chat(self, system, user, documents):
            return "Reduce the dose to 7 units tonight.", [documents[0]["id"]]

    med = {"drug": "Metformin", "action": "hold", "search_text": "metformin kidney function",
           "short_reason": "Kidney function too low"}
    out = explain(med, {"egfr": 19}, backend=Inventing(), index_dir=d, use_cache=False)
    assert out["why"] == "Kidney function too low"


def test_markdown_text_sections():
    secs = sections_from_text("# Title\nIntro words here.\n## Part two\nBody words for part two.")
    assert secs[1][0] == "Part two"
