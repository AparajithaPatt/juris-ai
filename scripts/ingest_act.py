"""Turn the Consumer Protection Act, 2019 PDF into searchable passages.

    python scripts/ingest_act.py path/to/consumer_protection_act_2019.pdf

Writes app/data/act_sections.json: one passage per section, with long sections split
into ~1,500-character parts on paragraph boundaries. Each passage keeps its section
number, heading, chapter and PDF page, so answers can cite "Section 69" precisely.

The India Code PDF is a scan with no text layer, so pages are OCR'd with Tesseract
(needs `tesseract` and `pdftoppm` on PATH). PDFs with a text layer are read directly.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "data" / "act_sections.json"
SOURCE_URL = "https://www.indiacode.nic.in/bitstream/123456789/18964/1/cpa.pdf"
MAX_CHARS = 1500

FOOTNOTE = re.compile(r"^\d+\.\s+\d{1,2}(st|nd|rd|th)\s+\w+,\s+\d{4}")
HEADING = re.compile(r"^(\d{1,3})\.\s+([A-Z][^\n]{2,160}?)\.?\s*[—–-]{1,2}\s*(.*)$")
CHAPTER = re.compile(r"^CHAPTER\s+([IVX]+)\s*$")


def page_texts(pdf: Path) -> list[str]:
    from pypdf import PdfReader

    texts = [(p.extract_text() or "") for p in PdfReader(str(pdf)).pages]
    if sum(len(t) for t in texts) > 2000:
        return texts
    if not (shutil.which("tesseract") and shutil.which("pdftoppm")):
        sys.exit("This PDF is scanned. Install tesseract-ocr and poppler-utils to OCR it.")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-r", "300", "-gray", "-png", str(pdf), f"{tmp}/p"], check=True)
        pages = sorted(Path(tmp).glob("p-*.png"))
        out = []
        for i, png in enumerate(pages, 1):
            print(f"  OCR page {i}/{len(pages)}", end="\r")
            res = subprocess.run(["tesseract", str(png), "-", "-l", "eng", "--psm", "6"],
                                 check=True, capture_output=True, text=True)
            out.append(res.stdout)
        print()
        return out


def clean_page(text: str) -> list[str]:
    lines = text.splitlines()
    kept = []
    for line in lines:
        if FOOTNOTE.match(line.strip()):
            break  # footnotes run to the bottom of the page
        kept.append(line)
    while kept and re.fullmatch(r"\s*\d{1,3}\s*", kept[-1] or "0"):
        kept.pop()  # trailing page number / blank lines
    return kept


def fix_ocr(s: str) -> str:
    s = s.replace("(/)", "(1)").replace("(J)", "(1)").replace("(Z)", "(2)")
    # Tesseract often reads clause "(b)" as "(6)" and "(i)" as "(7)" in this scan.
    if "(a)" in s and "(b)" not in s:
        head, sep, tail = s.partition("(a)")
        s = head + sep + re.sub(r"\((?:5|6)\)", "(b)", tail, count=1)
    s = re.sub(r"\(7\)(?=[^()]{0,400}\(ii\))", "(i)", s)
    return re.sub(r"[ \t]+", " ", s)


def parse(pages: list[str], first_page_number: int = 1) -> list[dict]:
    flat = [(page_no, line) for page_no, raw in enumerate(pages, first_page_number)
            for line in clean_page(raw)]
    sections: list[dict] = []
    chapter, chapter_title, pending_chapter = None, None, False
    expected = 1
    current = None
    i = 0
    while i < len(flat):
        page_no, line = flat[i]
        stripped = line.strip()
        i += 1
        m = CHAPTER.match(stripped)
        if m:
            chapter, pending_chapter = m.group(1), True
            continue
        if pending_chapter and stripped:
            chapter_title, pending_chapter = stripped.title(), False
            continue
        if re.match(rf"^{expected}\.\s+[A-Z]", stripped):
            # A heading can wrap onto the next line before its dash.
            candidate, used = stripped, 0
            h = HEADING.match(candidate)
            while not h and used < 2 and i + used < len(flat):
                candidate += " " + flat[i + used][1].strip()
                used += 1
                h = HEADING.match(candidate)
            if h:
                i += used
                current = {"section": expected, "heading": re.sub(r"\bete\b", "etc", h.group(2).strip()), "chapter": chapter,
                           "chapter_title": chapter_title, "page": page_no, "lines": [h.group(3)]}
                sections.append(current)
                expected += 1
                continue
        if current is not None:
            current["lines"].append(line)
    return sections


def paragraphs(lines: list[str]) -> list[str]:
    paras, buf = [], []
    for line in lines:
        if line.strip():
            buf.append(line.strip())
        elif buf:
            paras.append(" ".join(buf)); buf = []
    if buf:
        paras.append(" ".join(buf))
    joined = [re.sub(r"(\w)- (\w)", r"\1\2", fix_ocr(p)) for p in paras]
    joined = [p for p in joined if p]
    # Clause letters split across paragraphs: "(a) ..." then "(6) ..." is really "(b)".
    for i in range(1, len(joined)):
        if re.match(r"\((?:5|6)\)\s", joined[i]) and joined[i - 1].startswith("(a)"):
            joined[i] = "(b)" + joined[i][3:]
        if (joined[i].startswith("(7) ") and i + 1 < len(joined)
                and joined[i + 1].startswith("(ii)")):
            joined[i] = "(i)" + joined[i][3:]
    return joined


def to_passages(sections: list[dict], page_offset: int) -> list[dict]:
    out = []
    for s in sections:
        paras = paragraphs(s["lines"])
        chunks, buf = [], ""
        for p in paras:
            if buf and len(buf) + len(p) > MAX_CHARS:
                chunks.append(buf); buf = p
            else:
                buf = f"{buf}\n{p}" if buf else p
        if buf:
            chunks.append(buf)
        for i, text in enumerate(chunks or [""], 1):
            part = f" (part {i} of {len(chunks)})" if len(chunks) > 1 else ""
            out.append({
                "id": f"act-s{s['section']}-{i}",
                "title": f"Section {s['section']} — {s['heading']}{part}",
                "text": text,
                "section": s["section"],
                "chapter": s["chapter"],
                "chapter_title": s["chapter_title"],
                "source": {"label": f"Consumer Protection Act, 2019, s. {s['section']} (p. {s['page'] + page_offset})",
                           "url": SOURCE_URL},
            })
    return out


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    pages = page_texts(Path(sys.argv[1]))
    sections = parse(pages)
    found = [s["section"] for s in sections]
    print(f"Found {len(found)} sections (last: {found[-1] if found else None})")
    if found != list(range(1, 108)):
        print("Warning: expected sections 1-107 in order; check the OCR output.")
    # The India Code PDF prints page numbers starting at 4 on its first page.
    passages = to_passages(sections, page_offset=3)
    OUT.write_text(json.dumps(passages, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Wrote {len(passages)} passages to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
