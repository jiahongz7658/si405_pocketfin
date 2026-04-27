"""
Retrieval Tool
Hybrid search: BM25 (keyword) + FAISS (semantic).
Chunks document text and structured JSON fields, indexes both,
returns top-k grounded context with citations.
"""
import json
import re
from typing import List, Dict, Any


# ── Chunking ──────────────────────────────────────────────────────

def chunk_document(raw_text: str, schema: dict, source_file: str) -> List[Dict]:
    """
    Returns list of chunks:
    { text, source_file, field_path, chunk_type, page_hint }
    """
    chunks = []

    # 1. Chunk structured JSON fields (each leaf value = one chunk)
    chunks += _chunk_schema(schema, source_file)

    # 2. Chunk raw narrative text (sliding window 300 tokens, 50 overlap)
    chunks += _chunk_text(raw_text, source_file)

    return chunks


def _chunk_schema(schema: dict, source_file: str, prefix: str = "") -> List[Dict]:
    chunks = []
    for key, val in schema.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(val, dict):
            chunks += _chunk_schema(val, source_file, path)
        elif isinstance(val, list):
            for i, item in enumerate(val):
                if isinstance(item, dict):
                    label = item.get("label", f"item_{i}")
                    amount = item.get("amount", item.get("value", ""))
                    text = f"{path}[{i}]: {label} = {amount}"
                    chunks.append({
                        "text": text,
                        "source_file": source_file,
                        "field_path": f"{path}[{i}]",
                        "chunk_type": "schema_field",
                        "page_hint": 1,
                    })
        elif val is not None and key not in ("doc_type", "extraction_confidence", "missing_fields"):
            chunks.append({
                "text": f"{path}: {val}",
                "source_file": source_file,
                "field_path": path,
                "chunk_type": "schema_field",
                "page_hint": 1,
            })
    return chunks


def _chunk_text(text: str, source_file: str, window: int = 300, overlap: int = 50) -> List[Dict]:
    words = text.split()
    chunks = []
    i = 0
    while i < len(words):
        chunk_words = words[i: i + window]
        chunks.append({
            "text": " ".join(chunk_words),
            "source_file": source_file,
            "field_path": f"raw_text[{i}:{i+window}]",
            "chunk_type": "narrative",
            "page_hint": max(1, i // 400 + 1),
        })
        i += window - overlap
    return chunks


# ── Indexing ──────────────────────────────────────────────────────

class HybridIndex:
    def __init__(self):
        self.chunks: List[Dict] = []
        self._bm25 = None
        self._faiss_index = None
        self._embeddings = None
        self._model = None

    def build(self, chunks: List[Dict]):
        self.chunks = chunks
        texts = [c["text"] for c in chunks]

        # BM25
        try:
            from rank_bm25 import BM25Okapi
            tokenized = [t.lower().split() for t in texts]
            self._bm25 = BM25Okapi(tokenized)
        except ImportError:
            self._bm25 = None

        # FAISS + sentence-transformers
        try:
            import faiss
            import numpy as np
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer("all-MiniLM-L6-v2")
            self._embeddings = self._model.encode(texts, show_progress_bar=False).astype("float32")
            dim = self._embeddings.shape[1]
            self._faiss_index = faiss.IndexFlatL2(dim)
            self._faiss_index.add(self._embeddings)
        except ImportError:
            self._faiss_index = None

    def search(self, query: str, top_k: int = 6) -> List[Dict]:
        if not self.chunks:
            return []

        scores = [0.0] * len(self.chunks)

        # BM25 scores
        if self._bm25:
            bm25_scores = self._bm25.get_scores(query.lower().split())
            max_bm25 = max(bm25_scores) or 1.0
            for i, s in enumerate(bm25_scores):
                scores[i] += 0.4 * (s / max_bm25)

        # Semantic scores
        if self._faiss_index and self._model:
            import numpy as np
            q_emb = self._model.encode([query]).astype("float32")
            D, I = self._faiss_index.search(q_emb, min(top_k * 2, len(self.chunks)))
            max_d = max(D[0]) or 1.0
            for dist, idx in zip(D[0], I[0]):
                if idx < len(scores):
                    scores[idx] += 0.6 * (1 - dist / max_d)

        # If no index available, return first top_k
        if not self._bm25 and not self._faiss_index:
            return self.chunks[:top_k]

        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        results = []
        for i in ranked[:top_k]:
            chunk = dict(self.chunks[i])
            chunk["score"] = scores[i]
            results.append(chunk)
        return results


def rewrite_query(query: str) -> str:
    """
    Simple rule-based query rewriting for financial docs.
    In production this would call the LLM.
    """
    rewrites = {
        "profit": "net income profit earnings",
        "revenue": "revenue total sales income",
        "expenses": "expenses costs operating expenditures",
        "cash": "cash flow liquidity cash balance",
        "debt": "liabilities debt loans borrowed",
        "assets": "assets property equipment inventory",
    }
    q = query.lower()
    for keyword, expansion in rewrites.items():
        if keyword in q:
            return f"{query} {expansion}"
    return query


def format_citation(chunk: Dict) -> str:
    return f"[SOURCE: {chunk['source_file']} | {chunk['field_path']} | page {chunk['page_hint']}]"
