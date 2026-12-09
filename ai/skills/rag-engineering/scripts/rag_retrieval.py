"""Retrieval over a small local corpus: structure-aware chunking, BM25, a hashed-vector stand-in,
reciprocal rank fusion, a rerank step, access control at retrieval time, incremental re-indexing,
citations, and recall@k / MRR on a labelled query set.

The hashed vectors stand in for an embedding model so this runs offline; they capture spelling
overlap (shared character trigrams), not meaning.

Run: python rag_retrieval.py [--k 5]      (standard library only, Python 3.10+)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Sequence

ASSETS = Path(__file__).resolve().parent.parent / "assets"
STOPWORDS = frozenset("a an and are as at be by can do does for from how i if in is it its of on or the to what when which who with".split())
Json = dict


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    heading: str
    text: str
    groups: frozenset[str]
    updated_at: str
    content_hash: str

    @property
    def indexed_text(self) -> str:
        """Title and heading travel with the chunk so a section is findable by its context."""
        return f"{self.title} > {self.heading}\n{self.text}"


# ---------------------------------------------------------------- chunking


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def chunk_by_headings(doc: Json, max_words: int = 120) -> list[Chunk]:
    """One chunk per '## ' section; long sections split on paragraph boundaries, never mid-sentence."""
    chunks: list[Chunk] = []
    for section in re.split(r"(?m)^## ", doc["text"])[1:]:
        heading, _, body = section.partition("\n")
        parts, current = [], []
        for para in [p.strip() for p in body.split("\n\n") if p.strip()]:
            if current and len(" ".join(current + [para]).split()) > max_words:
                parts.append(" ".join(current))
                current = []
            current.append(para)
        parts.append(" ".join(current))
        for n, text in enumerate(parts):
            suffix = f"-{n + 1}" if len(parts) > 1 else ""
            chunks.append(Chunk(f"{doc['doc_id']}#{_slug(heading)}{suffix}", doc["doc_id"], doc["title"], heading.strip(),
                                text, frozenset(doc["groups"]), doc["updated_at"], _hash(heading + text)))
    return chunks


def chunk_fixed(doc: Json, size: int = 25) -> list[Chunk]:
    """Baseline: fixed word windows that ignore structure. Used only to compare against."""
    words = re.sub(r"(?m)^#+ .*$", "", doc["text"]).split()
    return [Chunk(f"{doc['doc_id']}@{i}", doc["doc_id"], doc["title"], "", " ".join(words[i:i + size]),
                  frozenset(doc["groups"]), doc["updated_at"], _hash(" ".join(words[i:i + size])))
            for i in range(0, len(words), size)]


# ---------------------------------------------------------------- lexical and vector scoring


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower()) if t not in STOPWORDS]


class BM25:
    def __init__(self, docs: Sequence[str], k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tfs = [Counter(tokens(d)) for d in docs]
        self.lens = [sum(tf.values()) for tf in self.tfs]
        self.avg = sum(self.lens) / max(1, len(self.lens))
        df = Counter(t for tf in self.tfs for t in tf)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: str) -> list[float]:
        q = tokens(query)
        out = []
        for tf, length in zip(self.tfs, self.lens):
            s = 0.0
            for t in q:
                f = tf.get(t, 0)
                if f:
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * length / self.avg))
            out.append(s)
        return out


def hashed_vector(text: str, dims: int = 512) -> list[float]:
    """Feature hashing of word tokens and character trigrams, L2-normalised."""
    vec = [0.0] * dims
    for tok in tokens(text):
        grams = [tok] + [f"#{tok}#"[i:i + 3] for i in range(len(tok))]
        for g in grams:
            h = int.from_bytes(hashlib.blake2b(g.encode("utf-8"), digest_size=8).digest(), "big")
            vec[h % dims] += -1.0 if (h >> 63) & 1 else 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def rrf(rankings: Iterable[Sequence[int]], k: int = 60) -> dict[int, float]:
    """Reciprocal rank fusion: rank-based, so BM25 and cosine scales never need calibrating."""
    fused: dict[int, float] = {}
    for ranking in rankings:
        for rank, idx in enumerate(ranking):
            fused[idx] = fused.get(idx, 0.0) + 1.0 / (k + rank + 1)
    return fused


# ---------------------------------------------------------------- index with ACL and incremental re-indexing


@dataclass
class Hit:
    chunk: Chunk
    score: float


class Index:
    def __init__(self, chunker: Callable[[Json], list[Chunk]] = chunk_by_headings):
        self.chunker = chunker
        self.chunks: list[Chunk] = []
        self._build()

    def _build(self) -> None:
        self.bm25 = BM25([c.indexed_text for c in self.chunks])
        self.vectors = [hashed_vector(c.indexed_text) for c in self.chunks]

    def upsert(self, docs: Iterable[Json]) -> dict[str, int]:
        """Re-chunk only changed docs, drop chunks of deleted docs, keep unchanged chunks as they are."""
        docs = list(docs)
        live = {d["doc_id"] for d in docs}
        old = {c.chunk_id: c for c in self.chunks}
        new = [c for d in docs for c in self.chunker(d)]
        stats = {"added": 0, "updated": 0, "unchanged": 0, "removed": 0}
        for c in new:
            prev = old.get(c.chunk_id)
            stats["added" if prev is None else "unchanged" if prev.content_hash == c.content_hash else "updated"] += 1
        new_ids = {c.chunk_id for c in new}
        stats["removed"] = sum(1 for cid, c in old.items() if cid not in new_ids or c.doc_id not in live)
        self.chunks = new
        if stats["added"] or stats["updated"] or stats["removed"]:
            self._build()  # a production index updates rows in place; a corpus this small rebuilds
        return stats

    def search(self, query: str, groups: Iterable[str], k: int = 5, mode: str = "hybrid+rerank", candidates: int = 20) -> list[Hit]:
        allowed = [i for i, c in enumerate(self.chunks) if c.groups & set(groups)]  # ACL before ranking
        bm = self.bm25.scores(query)
        qv = hashed_vector(query)
        lexical = sorted((i for i in allowed if bm[i] > 0), key=lambda i: -bm[i])[:candidates]
        semantic = sorted(allowed, key=lambda i: -cosine(qv, self.vectors[i]))[:candidates]
        if mode == "bm25":
            return [Hit(self.chunks[i], bm[i]) for i in lexical[:k]]
        if mode == "vector":
            return [Hit(self.chunks[i], cosine(qv, self.vectors[i])) for i in semantic[:k]]
        fused = rrf([lexical, semantic])
        order = sorted(fused, key=lambda i: -fused[i])
        if mode == "hybrid+rerank":
            order = rerank(query, [self.chunks[i] for i in order], [fused[i] for i in order], self.chunks)
        return [Hit(self.chunks[i], fused[i]) for i in order[:k]]


def rerank(query: str, chunks: list[Chunk], fused: list[float], all_chunks: list[Chunk]) -> list[int]:
    """Stand-in for a cross-encoder: query-term coverage of the chunk, ties broken by fused rank.
    A real reranker scores (query, chunk) pairs jointly with a model; the interface is the same."""
    q = set(tokens(query))
    index_of = {c.chunk_id: i for i, c in enumerate(all_chunks)}

    def coverage(c: Chunk) -> float:
        words = set(tokens(c.indexed_text))
        stems = {w[:5] for w in words}
        return sum(1.0 if t in words else 0.5 if t[:5] in stems else 0.0 for t in q) / max(1, len(q))

    ranked = sorted(range(len(chunks)), key=lambda j: (-coverage(chunks[j]), -fused[j]))
    return [index_of[chunks[j].chunk_id] for j in ranked]


# ---------------------------------------------------------------- retrieval metrics


def is_relevant(chunk: Chunk, query: Json) -> bool:
    norm = lambda s: " ".join(s.lower().split())
    return chunk.doc_id == query["answer_doc"] and norm(query["answer_text"]) in norm(chunk.text)


def evaluate(index: Index, queries: list[Json], k: int = 5, mode: str = "hybrid+rerank") -> Json:
    """recall@k: share of queries with a relevant chunk in the top k. MRR: mean of 1/rank of the first one."""
    hits_at_k, rr, misses = 0, 0.0, []
    for q in queries:
        ranked = index.search(q["query"], q["groups"], k=k, mode=mode)
        rank = next((n for n, h in enumerate(ranked, 1) if is_relevant(h.chunk, q)), None)
        hits_at_k += rank is not None
        rr += 1 / rank if rank else 0.0
        if rank is None:
            misses.append(q["id"])
    return {"mode": mode, "k": k, "recall_at_k": round(hits_at_k / len(queries), 3), "mrr": round(rr / len(queries), 3), "misses": misses}


# ---------------------------------------------------------------- citations


def build_context(hits: list[Hit]) -> tuple[str, dict[str, Chunk]]:
    """Numbered sources with ids and dates; the model cites [S1], [S2] and code checks them."""
    sources = {f"S{n}": h.chunk for n, h in enumerate(hits, 1)}
    body = "\n\n".join(f'<source id="{sid}" chunk="{c.chunk_id}" updated="{c.updated_at}">\n{c.text}\n</source>'
                       for sid, c in sources.items())
    return body, sources


def check_citations(answer: str, sources: dict[str, Chunk]) -> list[str]:
    """Problems with an answer's citations: none at all, or ids that were never provided."""
    cited = re.findall(r"\[(S\d+)\]", answer)
    if not cited:
        return ["answer cites no source"]
    return [f"unknown source {sid}" for sid in cited if sid not in sources]


# ---------------------------------------------------------------- corpus loading and CLI


def load(path: Path, key: str) -> list[Json]:
    return json.loads(path.read_text(encoding="utf-8"))[key]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Retrieval metrics on the local handbook corpus")
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args(argv)
    docs, queries = load(ASSETS / "corpus.json", "docs"), load(ASSETS / "queries.json", "queries")
    for chunker in (chunk_by_headings, chunk_fixed):
        index = Index(chunker)
        stats = index.upsert(docs)
        print(chunker.__name__, "chunks:", len(index.chunks), "index stats:", stats)
        for mode in ("bm25", "vector", "hybrid", "hybrid+rerank"):
            print(" ", json.dumps(evaluate(index, queries, args.k, mode)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
