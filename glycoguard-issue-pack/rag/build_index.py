"""python -m rag.build_index   (run from the repository root)"""
import json
import os

import numpy as np

from .backends import EMBED_MODEL, get_backend
from .ingest import load_all

INDEX_DIR = os.getenv("RAG_INDEX_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "index"))


def build(chunks=None, backend=None, index_dir=None):
    index_dir = index_dir or INDEX_DIR
    backend = backend or get_backend()
    chunks = chunks if chunks is not None else load_all()
    if not chunks:
        raise RuntimeError("No passages found. Check rag/sources.json and docs/guidelines/.")
    vecs = backend.embed([f"{c['title']}. {c['section']}. {c['text']}" for c in chunks], "search_document")
    vecs = vecs / np.clip(np.linalg.norm(vecs, axis=1, keepdims=True), 1e-9, None)
    os.makedirs(index_dir, exist_ok=True)
    np.save(os.path.join(index_dir, "embeddings.npy"), vecs)
    json.dump(chunks, open(os.path.join(index_dir, "chunks.json"), "w"), ensure_ascii=False)
    json.dump({"backend": backend.name, "embed_model": EMBED_MODEL, "passages": len(chunks)},
              open(os.path.join(index_dir, "meta.json"), "w"))
    print(f"Indexed {len(chunks)} passages into {index_dir}")


if __name__ == "__main__":
    build()
