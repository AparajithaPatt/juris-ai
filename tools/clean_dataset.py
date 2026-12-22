"""Clean the Q&A pairs recovered from the original thesis FAISS index.

Input : data/sectionsQA.recovered.json  (184 pairs, recovered with read_docstore.py)
Output: app/data/qa_pairs.json          (cleaned, deduplicated, section-tagged)
        data/CLEANING_REPORT.md         (every change, for transparency)

Run:  python tools/clean_dataset.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "sectionsQA.recovered.json"
OUT = ROOT / "app" / "data" / "qa_pairs.json"
REPORT = ROOT / "data" / "CLEANING_REPORT.md"

MOJIBAKE = {
    "â‚¹": "₹", "â€™": "'", "â€˜": "'", "â€œ": '"', "â€\x9d": '"', "â€”": "—",
    "â€“": "–", "â€¦": "...", "Â ": " ", "Â": "",
}

CHAPTERS = [  # (first section, last section, chapter) of the Consumer Protection Act, 2019
    (1, 2, "I"), (3, 9, "II"), (10, 27, "III"), (28, 73, "IV"),
    (74, 81, "V"), (82, 87, "VI"), (88, 93, "VII"), (94, 107, "VIII"),
]

# Hand-rewritten answers. The originals were informal, cited no section, and ended
# with follow-up questions that the generator had left in (index -> new answer).
REWRITES = {
    14: ("Under Section 58(1)(a)(i) of the Consumer Protection Act, 2019, the National Commission "
         "hears complaints where the value of goods or services paid as consideration exceeds the "
         "limit set by the Central Government. The Act originally said ₹10 crore, but the Consumer "
         "Protection (Jurisdiction of the District Commission, the State Commission and the National "
         "Commission) Rules, 2021 lowered it: since 30 December 2021 the National Commission hears "
         "complaints above ₹2 crore."),
    15: ("Yes. Under Section 58(1)(a)(ii), the National Commission can hear complaints against unfair "
         "contracts where the value of goods or services paid as consideration is above the National "
         "Commission's limit, which is ₹2 crore under the 2021 Jurisdiction Rules (the Act's original "
         "figure was ₹10 crore)."),
    26: ("Under Section 65 of the Consumer Protection Act, 2019, notices may be served by delivering or "
         "sending a copy by registered post with acknowledgment due, speed post, an approved courier "
         "service, or any other means of transmission of documents, including electronic means."),
    27: ("Yes. Under Section 65, a notice to an electronic service provider may be served at the "
         "address it displays on its platform. Such providers are required to designate a nodal officer "
         "to accept and process these notices."),
    28: ("Under Section 65, if the opposite party refuses to take delivery of a notice, or the notice is "
         "returned, the District, State or National Commission declares that the notice has been duly "
         "served."),
    29: ("Under Section 65(4), a notice is deemed to be sufficiently served if it is addressed, for the "
         "opposite party, to the place where its business or profession is carried on, and for the "
         "complainant, to the place where the complainant actually and voluntarily resides."),
    66: ("Under Section 73(3) of the Consumer Protection Act, 2019, an appeal against an order passed "
         "under Section 72 (penalty for non-compliance with orders) must be filed within thirty days "
         "from the date of the order of the District Commission, State Commission or National "
         "Commission. The appellate body may admit a late appeal if it is satisfied there was "
         "sufficient cause for the delay."),
}

IPC_NOTE = (" (Note: the Indian Penal Code has since been replaced by the Bharatiya Nyaya Sanhita, 2023, "
            "in force from 1 July 2024; the Act's own text still refers to section 21 of the IPC.)")


def chapter_of(section: int) -> str:
    for lo, hi, ch in CHAPTERS:
        if lo <= section <= hi:
            return ch
    return "?"


def fix_text(s: str) -> str:
    for bad, good in MOJIBAKE.items():
        s = s.replace(bad, good)
    s = re.sub(r"\baccording to Chapter (\w+),\s*(As per|As stated in)\s+", r"Under Chapter \1, ", s)
    s = re.sub(r"^according to", "According to", s)
    return re.sub(r"\s+", " ", s).strip()


def main() -> None:
    raw = json.loads(SRC.read_text(encoding="utf-8"))
    log: list[str] = []
    out, seen = [], set()
    for i, pair in enumerate(raw):
        q, a = fix_text(pair["question"]), fix_text(pair["answer"])
        if i in REWRITES:
            a = REWRITES[i]
            log.append(f"- #{i}: answer rewritten ({'outdated jurisdiction limit' if i in (14, 15) else 'informal / no section cited'})")
        key = (q.lower(), a.lower())
        if q.lower() in {k[0] for k in seen}:
            log.append(f"- #{i}: removed, duplicate of an earlier question")
            continue
        seen.add(key)
        fixed = re.sub(r"Chapter VII, Section (8[2-7])", r"Chapter VI, Section \1", a)
        if fixed != a:
            log.append(f"- #{i}: chapter corrected (product liability is Chapter VI, not VII)")
            a = fixed
        if "Indian Penal Code" in a and "Bharatiya" not in a:
            a = a.rstrip(".") + "." + IPC_NOTE
            log.append(f"- #{i}: added IPC → BNS note")
        secs = [int(s) for s in re.findall(r"[Ss]ection (\d+)", a + " " + q)]
        section = secs[0] if secs else None
        out.append({
            "id": f"qa-{len(out) + 1:03d}",
            "question": q,
            "answer": a,
            "section": section,
            "chapter": chapter_of(section) if section else None,
            "origin": "thesis dataset (2023), cleaned",
        })
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    REPORT.write_text(
        "# Dataset cleaning report\n\n"
        f"Recovered pairs: {len(raw)}. Kept after cleaning: {len(out)}.\n\n"
        "Global fixes: broken character encoding (e.g. `â‚¹` → `₹`), the phrase "
        "\"according to Chapter V,As per Section 74\" normalised, whitespace tidied.\n\n"
        "Per-item changes:\n\n" + "\n".join(log) + "\n",
        encoding="utf-8",
    )
    print(f"{len(raw)} -> {len(out)} pairs; {len(log)} logged changes")


if __name__ == "__main__":
    main()
