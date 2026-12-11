"""cite(query) -> the guideline passages that best support it, with the part of the guideline they sit in."""
import json
import os
import re
import sys
import urllib.parse

import numpy as np

from .backends import get_backend, tokens
from . import build_index

MIN_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.30"))  # tune with five good and five nonsense queries
_cache = {}


def _load(index_dir):
    if index_dir not in _cache:
        chunks = json.load(open(os.path.join(index_dir, "chunks.json")))
        vecs = np.load(os.path.join(index_dir, "embeddings.npy"))
        _cache[index_dir] = (chunks, vecs)
    return _cache[index_dir]


def excerpt(text, query, max_words=45):
    """The one or two sentences of a passage that share most words with the query."""
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    if not sents:
        return " ".join(text.split()[:max_words])
    q = set(tokens(query))
    best = max(range(len(sents)), key=lambda i: len(q & set(tokens(sents[i]))))
    out = sents[best]
    if len(out.split()) < 18 and best + 1 < len(sents):
        out += " " + sents[best + 1]
    words = out.split()
    return " ".join(words[:max_words]) + ("…" if len(words) > max_words else "")


def deep_link(chunk, shown):
    """A link that opens the guideline at this passage: the section's own anchor on the page, plus the
    browser's text highlight for the first words shown (Chrome, Edge and Safari scroll to and mark them;
    other browsers stop at the section). A table or figure is a picture, so it gets its anchor only."""
    url, anchor = chunk["url"].split("#")[0], chunk.get("anchor") or ""
    words = []
    if not chunk.get("from_picture"):
        for word in shown.split():
            if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9'’/-]*[,;:.]?", word):
                words.append(word.rstrip(",;:."))
                if len(words) == 7 or (word[-1] in ",;:." and len(words) >= 4):
                    break
                if word[-1] in ",;:.":      # the phrase must be an unbroken run of words on the page
                    words = []
            elif words:
                if len(words) >= 4:
                    break
                words = []
    mark = ":~:text=" + urllib.parse.quote(" ".join(words), safe="").replace("-", "%2D") if len(words) >= 4 else ""
    return url + ("#" + anchor + mark if anchor or mark else "")


def cite(query, k=2, backend=None, index_dir=None, min_score=None, where=None):
    """Returns up to k of {title, section, url, passage, score, id, text}. Empty list = no support found.
    where: an optional test on a passage's record, to search only part of the index (for example one drug's table rows)."""
    backend = backend or get_backend()
    chunks, vecs = _load(index_dir or build_index.INDEX_DIR)
    q = backend.embed([query], "search_query")[0]
    q = q / max(float(np.linalg.norm(q)), 1e-9)
    with np.errstate(all="ignore"):   # numpy on macOS warns here about values that are in fact fine
        scores = vecs @ q
        if where is not None:
            allowed = np.array([i for i, c in enumerate(chunks) if where(c)], dtype=int)
            if not len(allowed):
                return []
            near = allowed[np.argsort(-scores[allowed])[:25]]
        else:
            near = np.argsort(-scores)[:25]
    ranked = backend.rerank(query, [chunks[i]["text"] for i in near], top_n=min(len(near), max(k, 5)))
    floor = MIN_SCORE if min_score is None else min_score
    hits = []
    for pos, score in ranked:
        if score < floor or len(hits) == k:
            continue
        c = chunks[int(near[pos])]
        shown = excerpt(c["text"], query)
        hits.append({"title": c["title"], "section": c["section"], "url": c["url"], "link": deep_link(c, shown),
                     "passage": shown, "score": round(score, 3),
                     "id": c["id"], "text": c["text"]})
    return hits


if __name__ == "__main__":
    for h in cite(" ".join(sys.argv[1:]) or "treatment of a low blood glucose reading", k=3):
        print(f"{h['score']:.2f}  {h['title']}\n      part: {h['section']}\n      {h['passage']}\n      {h['url']}\n")
