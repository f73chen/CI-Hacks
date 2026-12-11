"""Cohere calls live here, plus an offline stand-in so tests run without a key."""
import hashlib
import os
import re

import numpy as np

EMBED_MODEL = os.getenv("COHERE_EMBED_MODEL", "embed-v5.0-pro")
RERANK_MODEL = os.getenv("COHERE_RERANK_MODEL", "rerank-v5.0-pro")
CHAT_MODEL = os.getenv("COHERE_CHAT_MODEL", "command-a-plus-05-2026")

STOP = set("a an and are as at be by for from has have if in is it its of on or that the this to was "
           "were when with who will not no than then".split())


def tokens(text):
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP]


class CohereBackend:
    name = "cohere"

    def __init__(self):
        import cohere
        key = (os.getenv("CO_API_KEY") or os.getenv("COHERE_API_KEY") or "").strip()  # the event's variable first
        if not key:
            raise RuntimeError("Set CO_API_KEY before using the guideline search.")
        self.co = cohere.ClientV2(api_key=key, timeout=20, max_retries=0)  # never hang the page; the caller falls back

    def embed(self, texts, kind):
        """kind is 'search_document' or 'search_query'."""
        out = []
        for i in range(0, len(texts), 96):
            r = self.co.embed(model=EMBED_MODEL, input_type=kind, texts=texts[i:i + 96],
                              embedding_types=["float"])
            e = r.embeddings
            vecs = getattr(e, "float_", None) or getattr(e, "float", None) or e
            out.extend(vecs)
        return np.asarray(out, dtype="float32")

    def rerank(self, query, docs, top_n):
        r = self.co.rerank(model=RERANK_MODEL, query=query, documents=docs, top_n=top_n)
        return [(x.index, float(x.relevance_score)) for x in r.results]

    def chat(self, system, user, documents):
        """documents: [{'id': str, 'data': {'title': str, 'text': str}}]. Returns (text, cited ids)."""
        r = self.co.chat(model=CHAT_MODEL, temperature=0, documents=documents,
                         messages=[{"role": "system", "content": system},
                                   {"role": "user", "content": user}])
        text = r.message.content[0].text.strip()
        known = {d["id"] for d in documents}
        by_text = {d["data"]["text"]: d["id"] for d in documents}
        cited = []
        for c in (getattr(r.message, "citations", None) or []):
            for s in (getattr(c, "sources", None) or []):
                doc = getattr(s, "document", None) or {}
                for cand in (getattr(s, "id", None), doc.get("id"), by_text.get(doc.get("text"))):
                    if cand in known and cand not in cited:
                        cited.append(cand)
        return text, cited


class FakeBackend:
    """Word-overlap stand-in. Good enough to test the plumbing, not the quality."""
    name = "fake"
    DIM = 512

    def embed(self, texts, kind):
        out = np.zeros((len(texts), self.DIM), dtype="float32")
        for i, t in enumerate(texts):
            for w in tokens(t):
                out[i, int(hashlib.md5(w.encode()).hexdigest(), 16) % self.DIM] += 1.0
        return out

    def rerank(self, query, docs, top_n):
        q = set(tokens(query))
        scored = [(i, len(q & set(tokens(d))) / max(1, len(q))) for i, d in enumerate(docs)]
        return sorted(scored, key=lambda x: -x[1])[:top_n]

    def chat(self, system, user, documents):
        return "The guideline supports this step for this patient.", [documents[0]["id"]]


class GroqBackend(FakeBackend):
    """A temporary stand-in while the Cohere key does not work. Groq serves no embedding model, so
    the first pass stays word matching over the offline index, and a Groq chat model then picks
    which of those candidates best supports the rule (in place of Cohere Rerank). It only orders
    guideline passages: it never sees a patient and never chooses an action. Switch back to
    Cohere before judging: unset GROQ_API_KEY, set CO_API_KEY and rebuild the index."""
    name = "groq"
    CANDIDATES = 10
    MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1") + "/chat/completions"

    def rerank(self, query, docs, top_n):
        import json
        import urllib.request
        key = (os.getenv("GROQ_API_KEY") or "").strip()
        if not key:
            raise RuntimeError("Set GROQ_API_KEY before using Groq for the guideline search.")
        docs = docs[:self.CANDIDATES]   # nearest first; a short request stays inside Groq's per-minute token limit
        listing = "\n\n".join(f"[{i}] {' '.join(d.split())[:500]}" for i, d in enumerate(docs))
        body = {"model": self.MODEL, "response_format": {"type": "json_object"}, "messages": [
            {"role": "system", "content":
                "You rank passages from Canadian diabetes guidelines. Given a statement and numbered passages, "
                "score how directly each passage states or supports the statement, from 0 (unrelated) to 1 "
                "(states it). Answer with JSON only: {\"scores\": [{\"index\": 0, \"score\": 0.0}]}. "
                "List only passages scoring 0.3 or more, best first. An empty list is a valid answer."},
            {"role": "user", "content": f"Statement: {query}\n\nPassages:\n\n{listing}"}]}
        request = urllib.request.Request(self.URL, data=json.dumps(body).encode(), method="POST", headers={
            "Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "glycoguard-demo"})
        import time
        import urllib.error
        for attempt in (1, 2):
            try:
                with urllib.request.urlopen(request, timeout=20) as response:
                    answer = json.load(response)
                break
            except urllib.error.HTTPError as error:
                wait = float(error.headers.get("retry-after") or 0) if error.code == 429 else None
                if attempt == 2 or wait is None or wait > 8:   # say which error it was, then let the caller fall back
                    raise RuntimeError(f"Groq HTTP {error.code}: {error.read()[:200].decode(errors='replace')}") from None
                time.sleep(wait + 0.2)
        scored, seen = [], set()
        for item in json.loads(answer["choices"][0]["message"]["content"]).get("scores", []):
            i, score = int(item["index"]), float(item["score"])
            if 0 <= i < len(docs) and i not in seen:     # a passage number it made up is dropped
                seen.add(i)
                scored.append((i, max(0.0, min(1.0, score))))
        return sorted(scored, key=lambda x: -x[1])[:top_n]


def get_backend():
    return FakeBackend() if os.getenv("RAG_FAKE") == "1" else CohereBackend()
