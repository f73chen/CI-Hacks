"""Guideline search with citations (Cohere Embed + Rerank + grounded chat).

    python -m rag.build_index            # once, needs COHERE_API_KEY and internet
    python -m rag.cite "metformin kidney function"

    from rag.cite import cite
    from rag.explain import explain
"""
