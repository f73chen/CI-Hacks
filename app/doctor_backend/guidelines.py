"""Small, source-linked guideline index. Cache contains public text vectors only."""
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

from model import Unavailable

HERE = Path(__file__).resolve().parent
CORPUS = HERE / "guidelines.json"


def corpus():
    return json.loads(CORPUS.read_text())


def topic_query(intake):
    patient = intake["patient"]
    terms = " ".join(patient["history"]).lower()
    medications = " ".join(m["name"] for m in patient["homeMedications"] + (intake["hospitalMedications"] or [])).lower()
    topics = {"hypoglycemia", "monitoring"}
    if "type 1" in terms:
        topics.add("type1")
    if "type 2" in terms:
        topics.add("type2")
    if "kidney" in terms or "renal" in terms:
        topics.add("renal")
    if "insulin" in medications:
        topics.add("insulin")
    if "metformin" in medications:
        topics.add("metformin")
    if any(drug in medications for drug in ("empagliflozin", "dapagliflozin", "canagliflozin")):
        topics.add("sglt2")
    if intake["note"].strip():
        topics.add("intake")
    return topics


def contextual_passages(topics):
    return [p for p in corpus() if set(p["tags"]) & topics
            and (p["chapter"] not in {12, 13} or f"type{1 if p['chapter'] == 12 else 2}" in topics)
            and ("sglt2" not in p["tags"] or "sglt2" in topics)
            and ("metformin" not in p["tags"] or "metformin" in topics)]


def cosine(a, b):
    if len(a) != len(b) or not a:
        raise Unavailable("Guideline embedding dimensions do not match.")
    denom = math.hypot(*a) * math.hypot(*b)
    return sum(x * y for x, y in zip(a, b)) / denom if denom else -1


def embed(client, call, texts, input_type):
    model = os.environ.get("COHERE_EMBED_MODEL", "embed-v5.0-pro")
    inputs = [{"content": [{"type": "text", "text": text}]} for text in texts]
    response = call(client.embed, model=model, inputs=inputs, input_type=input_type, embedding_types=["float"])
    vectors = response.embeddings.float_
    if not vectors or len(vectors) != len(texts) or any(not v or not all(math.isfinite(x) for x in v) for v in vectors):
        raise Unavailable("Cohere returned an invalid guideline embedding.")
    return vectors


def build_index(client, call):
    passages = corpus()
    texts = [f"{p['title']} / {p['section']}\n{p['excerpt']}" for p in passages]
    entries = {}
    for offset in range(0, len(texts), 96):
        entries.update(zip((p["id"] for p in passages[offset:offset + 96]),
                           embed(client, call, texts[offset:offset + 96], "search_document")))
    path = Path(os.environ.get("DOCTOR_GUIDELINE_INDEX", HERE / ".cache" / "index.json"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as output:
        json.dump({"identity": index_identity(), "vectors": entries}, output)
    os.replace(output.name, path)


def index_identity():
    return [os.environ.get("COHERE_EMBED_MODEL", "embed-v5.0-pro"), hashlib.sha256(CORPUS.read_bytes()).hexdigest()]


def retrieve(intake, client=None, call=None):
    topics = topic_query(intake)
    candidates = contextual_passages(topics)
    if not candidates:
        raise Unavailable("No relevant guideline passages were found.")
    if client is None:
        return candidates
    path = Path(os.environ.get("DOCTOR_GUIDELINE_INDEX", HERE / ".cache" / "index.json"))
    if not path.is_file():
        raise Unavailable("Guideline index unavailable. Build it with workflow.py index.")
    index = json.loads(path.read_text())
    if index["identity"] != index_identity():
        raise Unavailable("Guideline index is stale. Rebuild it with workflow.py index.")
    query = "Hospital diabetes medication review and low glucose monitoring: " + ", ".join(sorted(topics))
    query_vector, = embed(client, call, [query], "search_query")
    ranked = sorted(candidates, key=lambda p: cosine(index["vectors"][p["id"]], query_vector), reverse=True)[:8]
    result = call(client.rerank, model=os.environ.get("COHERE_RERANK_MODEL", "rerank-v5.0-pro"),
                  query=query, documents=[p["excerpt"] for p in ranked], top_n=min(5, len(ranked)))
    indices = dict.fromkeys(item.index for item in result.results)
    if not indices or any(not 0 <= index < len(ranked) for index in indices):
        raise Unavailable("Reranking returned no usable guideline passages.")
    return [ranked[index] for index in indices]
