"""Hybrid retrieval over the knowledge base: BM25 (keywords) + WordLlama (meaning).

The original 2023 prototype used LangChain + FAISS + sentence-transformers. That stack
needs PyTorch (~1 GB RAM), which does not fit a free 512 MB server, so this version uses:

* BM25 with light stemming and a small plain-language synonym map, so everyday words
  ("fake", "ad", "refund") reach the statutory wording ("spurious", "advertisement").
* WordLlama static embeddings (~30 MB, numpy only) for paraphrases BM25 misses.
* Reciprocal rank fusion to merge the two rankings.

With a few hundred passages, exact search in numpy takes well under a millisecond, so no
vector database is needed. scripts/evaluate.py measures each method on held-out questions.
"""
from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .config import DATA_DIR

log = logging.getLogger("juris.retrieval")

STOPWORDS = set("""
a an the and or of to in on for by with from at as is are was were be been being it its this that
these those i me my we our you your he she they them their what which who whom whose when where why
how can could should would will shall may might must do does did done has have had not no nor so if
than then there here any all some such about into under over per also only own same other very just
act section sections chapter consumer protection 2019 please tell explain mean means
""".split())

# Plain-language words -> words the Act uses. Applied to queries only.
SYNONYMS = {
    "fake": "spurious counterfeit", "counterfeit": "spurious", "duplicate": "spurious",
    "ad": "advertisement", "ads": "advertisement", "advert": "advertisement",
    "advertising": "advertisement", "celebrity": "endorser endorsement",
    "influencer": "endorser endorsement", "promote": "endorse",
    "refund": "refund compensation", "money": "compensation refund",
    "court": "commission", "forum": "commission", "case": "complaint",
    "sue": "complaint liability action", "deadline": "limitation period", "late": "limitation",
    "broken": "defective defect", "faulty": "defective defect", "damaged": "defective",
    "injured": "harm injury", "exploded": "defective harm", "explode": "defective harm",
    "burnt": "harm injury", "burned": "harm injury", "sick": "harm injury", "hurt": "harm injury", "died": "death", "killed": "death",
    "online": "electronic e-commerce", "app": "electronic e-commerce platform",
    "ecommerce": "e-commerce electronic", "website": "electronic platform",
    "shop": "seller trader", "shopkeeper": "seller trader", "store": "seller trader",
    "company": "manufacturer trader", "maker": "manufacturer", "brand": "manufacturer",
    "jail": "imprisonment", "prison": "imprisonment", "fine": "penalty fine",
    "punishment": "penalty imprisonment", "challenge": "appeal", "lakh": "lakh value",
    "crore": "crore value", "cost": "fee value", "costs": "fee value", "charges": "fee",
    "mediator": "mediation", "settle": "mediation settlement", "settlement": "mediation",
    "judge": "president member", "officer": "officer authority",
    "food": "adulterant", "adulterated": "adulterant", "mixed": "adulterant",
}

_SUFFIXES = ("ations", "ation", "ments", "ment", "ness", "ings", "ing", "ies", "ied", "ers",
             "er", "ed", "es", "s")


def stem(word: str) -> str:
    for suf in _SUFFIXES:
        if len(word) > len(suf) + 3 and word.endswith(suf):
            return word[: -len(suf)] + ("y" if suf in ("ies", "ied") else "")
    return word


def tokenize(text: str, expand: bool = False) -> list[str]:
    words = re.findall(r"[a-z0-9₹]+(?:-[a-z]+)?", text.lower())
    if expand:
        extra = [w for word in words for w in SYNONYMS.get(word, "").split()]
        words = words + extra
    return [stem(w) for w in words if w not in STOPWORDS and len(w) > 1]


@dataclass
class Passage:
    id: str
    title: str          # the question, or "Section 69 — Limitation period"
    text: str
    section: int | None
    chapter: str | None
    origin: str
    kind: str           # "qa" | "note" | "act"
    source: dict | None = None

    @property
    def search_text(self) -> str:
        return f"{self.title}\n{self.text}"

    def public(self) -> dict:
        return {
            "id": self.id, "title": self.title, "text": self.text, "section": self.section,
            "chapter": self.chapter, "origin": self.origin, "kind": self.kind, "source": self.source,
        }


@dataclass
class Hit:
    passage: Passage
    score: float            # fused score (for ordering only)
    similarity: float       # cosine similarity, or -1 when embeddings are off
    keyword: float          # BM25 score
    ranks: dict = field(default_factory=dict)


def load_passages(data_dir: Path = DATA_DIR) -> list[Passage]:
    passages: list[Passage] = []
    act_file = data_dir / "act_sections.json"
    if act_file.exists():
        for row in json.loads(act_file.read_text(encoding="utf-8")):
            passages.append(Passage(row["id"], row["title"], row["text"], row.get("section"),
                                    row.get("chapter"), "Consumer Protection Act, 2019 (official text)",
                                    "act", row.get("source")))
    for name, kind in (("notes.json", "note"), ("qa_pairs.json", "qa")):
        path = data_dir / name
        if not path.exists():
            continue
        for row in json.loads(path.read_text(encoding="utf-8")):
            passages.append(Passage(row["id"], row["question"], row["answer"], row.get("section"),
                                    row.get("chapter"), row.get("origin", ""), kind, row.get("source")))
    return passages


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.4, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = [Counter(d) for d in docs]
        self.lengths = np.array([len(d) for d in docs], dtype=float)
        self.avg = float(self.lengths.mean()) if len(docs) else 0.0
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: list[str]) -> np.ndarray:
        out = np.zeros(len(self.docs))
        for term in set(query):
            idf = self.idf.get(term)
            if idf is None:
                continue
            for i, doc in enumerate(self.docs):
                tf = doc.get(term)
                if tf:
                    norm = self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avg)
                    out[i] += idf * tf * (self.k1 + 1) / (tf + norm)
        return out


class Embedder:
    """WordLlama wrapper. Returns None from load() if the model is unavailable."""

    def __init__(self, model):
        self.model = model

    @classmethod
    def load(cls) -> "Embedder | None":
        try:
            from wordllama import WordLlama
            return cls(WordLlama.load())
        except Exception as exc:  # pragma: no cover - depends on the environment
            log.warning("Embeddings unavailable, using keyword search only: %s", exc)
            return None

    def embed(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.model.embed(texts, norm=True), dtype=np.float32)


class Retriever:
    def __init__(self, passages: list[Passage], embedder: Embedder | None = None):
        self.passages = passages
        self.bm25 = BM25([tokenize(p.search_text) for p in passages])
        self.embedder = embedder
        self.matrix = embedder.embed([p.search_text for p in passages]) if embedder else None

    @property
    def mode(self) -> str:
        return "hybrid" if self.embedder is not None else "keyword"

    def search(self, query: str, k: int = 6, method: str = "hybrid") -> list[Hit]:
        kw = self.bm25.scores(tokenize(query, expand=True))
        sim = None
        if self.matrix is not None and method in ("hybrid", "embedding"):
            sim = self.matrix @ self.embedder.embed([query])[0]

        if method == "keyword" or sim is None:
            fused = kw.copy()
        elif method == "embedding":
            fused = sim.copy()
        else:  # reciprocal rank fusion
            rank_kw = np.empty(len(kw)); rank_kw[np.argsort(-kw)] = np.arange(len(kw))
            rank_em = np.empty(len(sim)); rank_em[np.argsort(-sim)] = np.arange(len(sim))
            fused = 1.0 / (60 + rank_kw) + 1.0 / (60 + rank_em)
            fused[kw == 0] -= 1.0 / (60 + len(kw))  # no shared word: nudge down a little

        order = np.argsort(-fused)[:k]
        return [
            Hit(self.passages[i], float(fused[i]), float(sim[i]) if sim is not None else -1.0,
                float(kw[i]))
            for i in order
        ]

    def is_relevant(self, hits: list[Hit]) -> bool:
        """Rough check that the question is about something the knowledge base covers."""
        if not hits:
            return False
        top = hits[0]
        if top.similarity >= 0:
            return top.similarity >= 0.25 or max(h.keyword for h in hits) >= 7.0
        return max(h.keyword for h in hits) >= 5.0

    @staticmethod
    def is_confident(hits: list[Hit]) -> bool:
        """True when the best match is close; used to word the retrieval-only reply."""
        return bool(hits) and (hits[0].similarity >= 0.4 or hits[0].keyword >= 12.0)
