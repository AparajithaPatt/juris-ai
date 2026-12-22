"""Measure retrieval quality on held-out, plain-language questions.

For each method (keyword, embedding, hybrid) it reports:
  hit@1 / hit@3 : share of questions where a passage from a correct section is ranked 1st / in the top 3
  MRR           : mean reciprocal rank of the first correct passage (top 10)
and, for the scope check, how many in-scope questions are accepted and out-of-scope ones rejected.

Run:  python scripts/evaluate.py            (writes docs/evaluation.md as well)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.retrieval import Embedder, Retriever, load_passages  # noqa: E402


def main() -> None:
    spec = json.loads((ROOT / "scripts" / "eval_questions.json").read_text(encoding="utf-8"))
    retriever = Retriever(load_passages(), Embedder.load())
    methods = ["keyword", "embedding", "hybrid"] if retriever.embedder else ["keyword"]
    rows, misses = [], []
    for method in methods:
        h1 = h3 = rr = 0.0
        for item in spec["in_scope"]:
            hits = retriever.search(item["q"], k=10, method=method)
            ranks = [i for i, h in enumerate(hits) if h.passage.section in item["sections"]]
            if ranks:
                h1 += ranks[0] == 0
                h3 += ranks[0] < 3
                rr += 1 / (ranks[0] + 1)
            if method == "hybrid" and (not ranks or ranks[0] >= 3):
                misses.append((item["q"], item["sections"], [h.passage.section for h in hits[:3]]))
        n = len(spec["in_scope"])
        rows.append((method, h1 / n, h3 / n, rr / n))

    accepted = sum(retriever.is_relevant(retriever.search(i["q"])) for i in spec["in_scope"])
    rejected = sum(not retriever.is_relevant(retriever.search(q)) for q in spec["out_of_scope"])

    lines = [
        "# Retrieval evaluation",
        "",
        f"{len(spec['in_scope'])} held-out questions in everyday language (`scripts/eval_questions.json`), "
        f"searched against {len(retriever.passages)} passages. A hit means a passage from a correct section.",
        "",
        "| Method | hit@1 | hit@3 | MRR |",
        "|---|---|---|---|",
        *[f"| {m} | {a:.0%} | {b:.0%} | {c:.2f} |" for m, a, b, c in rows],
        "",
        f"Scope check: {accepted}/{len(spec['in_scope'])} in-scope questions accepted, "
        f"{rejected}/{len(spec['out_of_scope'])} out-of-scope questions declined.",
        "",
    ]
    if misses:
        lines += ["Hybrid misses (expected → top 3 returned):", ""]
        lines += [f"- {q} — expected {exp} → got {got}" for q, exp, got in misses]
    report = "\n".join(lines) + "\n"
    print(report)
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "evaluation.md").write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
