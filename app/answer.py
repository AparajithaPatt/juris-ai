"""Turn a question into a grounded, cited answer.

AI mode     : retrieved passages are numbered and given to the language model, which must
              answer only from them and cite them as [1], [2]...
Retrieval   : with no API key (or if the provider is down) JURIS replies with the closest
              explanation and the matching text of the Act, still cited, so the app always works.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from .llm import LLMClient, LLMUnavailable
from .retrieval import Hit, Passage, Retriever

log = logging.getLogger("juris.answer")

LANGUAGES = {
    "en": "English", "hi": "Hindi", "ta": "Tamil", "te": "Telugu", "kn": "Kannada",
    "ml": "Malayalam", "bn": "Bengali", "mr": "Marathi",
}

UPDATES = """Updates since the Act was passed (always apply these):
- Pecuniary limits were changed by the Consumer Protection (Jurisdiction of the District Commission, the State Commission and the National Commission) Rules, 2021 (from 30 December 2021): District Commission up to ₹50 lakh; State Commission above ₹50 lakh up to ₹2 crore; National Commission above ₹2 crore. The figures printed in Sections 34, 47 and 58 (₹1 crore / ₹10 crore) are outdated.
- No filing fee for complaints up to ₹5 lakh (Rule 7, Consumer Protection (Consumer Disputes Redressal Commissions) Rules, 2020).
- Complaints are filed online on the e-Jagriti portal (e-jagriti.gov.in).
- The National Consumer Helpline (call 1915, WhatsApp 8800001915, consumerhelpline.gov.in) helps resolve grievances before litigation.
- The Indian Penal Code was replaced by the Bharatiya Nyaya Sanhita, 2023 from 1 July 2024."""

SYSTEM_PROMPT = """You are JURIS, a friendly guide that explains India's Consumer Protection Act, 2019 in plain language to ordinary people.

Rules:
1. Answer ONLY from the numbered sources provided and the updates list. Never invent sections, amounts, time limits or procedures.
2. Cite sources inline with their numbers in square brackets, like [1] or [2][3], right after the sentence they support. Mention section numbers (e.g. "Section 69") when the sources give them.
3. Prefer sources marked "Act text" for what the law says; use "Explanation" and "Current rules" sources to explain it simply.
4. If the person describes their own problem, briefly explain which rules apply and give 2-4 practical next steps (for example: keep bills and records, contact the seller in writing, call the National Consumer Helpline 1915, file on e-Jagriti, which commission to approach).
5. If the sources do not answer the question, say so honestly in one or two sentences and suggest the National Consumer Helpline or a lawyer. If the question is not about consumer protection in India, say you can only help with the Consumer Protection Act, 2019.
6. Be concise: usually under 200 words. Use short paragraphs or a few bullet points ("- "). Use **bold** sparingly. No headings, no tables.
7. Do not add a "this is not legal advice" disclaimer; the app shows one.
8. Write the answer in {language}. Keep section numbers, ₹ amounts and source numbers like [1] as they are.

{updates}"""

SUGGESTIONS = [
    "I bought a phone 2 years ago that was faulty. Is it too late to complain?",
    "Which commission handles a complaint worth ₹80 lakh?",
    "Can a celebrity be penalised for endorsing a misleading ad?",
    "What's the punishment for selling fake (spurious) goods?",
    "How can I file a consumer complaint online?",
    "Who is liable if a defective product injures me?",
]

JURISDICTION_HINT = re.compile(r"lakh|crore|which (commission|forum)|jurisdiction|pecuniary", re.I)


@dataclass
class Answer:
    text: str
    mode: str                 # "ai" | "retrieval"
    model: str | None
    sources: list[dict]
    in_scope: bool
    notice: str | None = None


def _label(p: Passage) -> str:
    if p.kind == "act":
        return f"Act text — {p.title}"
    if p.kind == "note":
        return f"Current rules / summary — {p.title}"
    return f"Explanation — {p.title}"


def select_sources(retriever: Retriever, query: str, hits: list[Hit], k: int = 6) -> list[Passage]:
    chosen: list[Passage] = []
    for h in hits:
        if len(chosen) < k and h.passage.id not in {c.id for c in chosen}:
            chosen.append(h.passage)
    # Make sure the Act's own wording for the best-matching section is in front of the model.
    top = next((p for p in chosen if p.kind in ("qa", "note") and p.section), None)
    if top and not any(p.kind == "act" and p.section == top.section for p in chosen):
        act = next((p for p in retriever.passages if p.kind == "act" and p.section == top.section), None)
        if act:
            chosen = chosen[: k - 1] + [act]
    needs_limits = JURISDICTION_HINT.search(query) or any(p.section in (34, 47, 58) for p in chosen)
    if needs_limits and not any(p.id == "note-jurisdiction" for p in chosen):
        note = next((p for p in retriever.passages if p.id == "note-jurisdiction"), None)
        if note:
            chosen = chosen[: k - 1] + [note]
    return chosen


def _public_sources(passages: list[Passage], cited: set[int]) -> list[dict]:
    return [{"n": i, **p.public(), "cited": i in cited} for i, p in enumerate(passages, 1)]


def _retrieval_query(message: str, history: list[dict]) -> str:
    """Short follow-ups ("what about online?") borrow the previous question for context."""
    if len(message.split()) < 8:
        prev = [h["content"] for h in history if h.get("role") == "user"]
        if prev:
            return f"{prev[-1]} {message}"
    return message


def answer_question(message: str, retriever: Retriever, llm: LLMClient | None,
                    history: list[dict] | None = None, language: str = "en") -> Answer:
    history = history or []
    query = _retrieval_query(message, history)
    hits = retriever.search(query, k=8)
    in_scope = retriever.is_relevant(hits)
    passages = select_sources(retriever, query, hits)

    if llm is not None:
        try:
            return _ai_answer(message, history, passages, llm, language, in_scope)
        except LLMUnavailable as exc:
            log.warning("Falling back to retrieval-only answer: %s", exc)
            fallback = _retrieval_answer(passages, hits, in_scope, retriever)
            fallback.notice = "The AI model is busy right now, so here are the closest passages instead."
            return fallback
    return _retrieval_answer(passages, hits, in_scope, retriever)


def _ai_answer(message: str, history: list[dict], passages: list[Passage], llm: LLMClient,
               language: str, in_scope: bool) -> Answer:
    sources_block = "\n\n".join(
        f"[{i}] {_label(p)}\n{p.text}" for i, p in enumerate(passages, 1)
    )
    messages = [{"role": "system", "content": SYSTEM_PROMPT.format(
        language=LANGUAGES.get(language, "English"), updates=UPDATES)}]
    for turn in history[-6:]:
        if turn.get("role") in ("user", "assistant") and turn.get("content"):
            messages.append({"role": turn["role"], "content": str(turn["content"])[:1500]})
    messages.append({"role": "user", "content": f"Sources:\n\n{sources_block}\n\nQuestion: {message}"})
    text, model = llm.chat(messages)
    text = re.sub(r"【[^】]*】", "", text).strip()  # stray citation markers some models emit
    cited = {int(n) for n in re.findall(r"\[(\d{1,2})\]", text) if 1 <= int(n) <= len(passages)}
    return Answer(text, "ai", model, _public_sources(passages, cited), in_scope)


def _excerpt(text: str, limit: int = 420) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(",;:") + "…"


def _retrieval_answer(passages: list[Passage], hits: list[Hit], in_scope: bool,
                      retriever: Retriever) -> Answer:
    if not in_scope:
        return Answer(
            "I can only help with questions about India's Consumer Protection Act, 2019 — things like "
            "defective products, poor services, misleading ads, refunds, and how to file a consumer "
            "complaint. Could you rephrase your question in that context?",
            "retrieval", None, [], False,
        )
    numbered = list(enumerate(passages, 1))
    explain = next(((n, p) for n, p in numbered if p.kind in ("qa", "note")), None)
    act = None
    if explain and explain[1].section:
        act = next(((n, p) for n, p in numbered if p.kind == "act" and p.section == explain[1].section), None)
    act = act or next(((n, p) for n, p in numbered if p.kind == "act"), None)
    parts, cited = [], set()
    if not Retriever.is_confident(hits):
        parts.append("I'm not fully sure this matches your question, but these are the closest passages I found.")
    if explain:
        n, p = explain
        parts.append(f"{p.text} [{n}]")
        cited.add(n)
    if act:
        n, p = act
        parts.append(f"**From the Act, Section {p.section}:** “{_excerpt(p.text)}” [{n}]")
        cited.add(n)
    limits = next(((n, p) for n, p in numbered if p.id == "note-jurisdiction"), None)
    if limits and limits[0] not in cited:
        parts.append(f"Note: the money limits for each commission were updated in 2021 — District up to ₹50 lakh, "
                     f"State up to ₹2 crore, National above ₹2 crore. [{limits[0]}]")
        cited.add(limits[0])
    return Answer("\n\n".join(parts), "retrieval", None, _public_sources(passages, cited), True)
