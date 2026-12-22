# JURIS.AI

**Plain-language answers about India's Consumer Protection Act, 2019, with a citation to the exact section for every claim.**

Most people who get a faulty product, a bad service or a misleading ad never use the consumer protection law, because they don't know what it says or where to start. JURIS lets them describe the problem in their own words, typed or spoken. It answers in simple language and shows the sections of the Act it relied on, and each citation opens the source text.

**Live demo:** `https://<your-app>.onrender.com` · **Paper:** [JURIS.AI: A Legal Assistant for Understanding the Consumer Protection Act, 2019](https://ijcrt.org/fulltext.php?paper=IJCRTBG02015) (IJCRT, Vol. 13, Issue 9, Sept 2025)

![JURIS welcome screen](docs/screenshot-welcome.png)

## What it does

- **Answers questions in everyday words.** For example, "My phone broke after 2 years, is it too late?" or "Can a celebrity be fined for a fake ad?"
- **Cites every claim.** Numbered citations open the passage it came from: the Act's own text, a plain-language explanation, or a note on rules that have changed since 2019.
- **Stays current.** The Act still prints the 2019 money limits for each commission. JURIS knows about the 2021 Jurisdiction Rules (District Commission up to ₹50 lakh, State Commission up to ₹2 crore, National Commission above that), the filing fees, the e-Jagriti portal and the 1915 helpline.
- **Gives practical next steps.** When you describe your own problem, it tells you what records to keep, who to contact, and which commission to file with.
- **Works by voice and in other languages.** You can speak a question and have the answer read aloud (browser speech APIs). With an AI model connected, it can also answer in Hindi, Tamil, Telugu, Kannada, Malayalam, Bengali or Marathi.
- **Works without an AI model.** With no API key, or if the provider is down, it still answers by showing the closest explanation and the matching section of the Act.

![Source panel](docs/screenshot-sources.png)

## How it works

```mermaid
flowchart LR
    Q[Question<br/>typed or spoken] --> R{Hybrid retrieval}
    R -->|BM25 + synonyms| K[(340 passages)]
    R -->|WordLlama embeddings| K
    K --> F[Top passages<br/>numbered 1..6<br/>+ Act text for the top section<br/>+ 2021 limits if money is mentioned]
    F --> L[LLM: answer only from sources,<br/>cite as 1, 2]
    L --> A[Answer + clickable citations]
    F -. no API key / provider down .-> X[Retrieval-only answer:<br/>best explanation + Act excerpt]
```

**Knowledge base (340 passages)**

| Source | Passages | Notes |
|---|---|---|
| Full text of the Act, all 107 sections | 151 | OCR'd from the official India Code PDF; long sections split on sub-section boundaries; every passage records its section, chapter and page |
| Plain-language Q&A from the thesis dataset | 176 | Recovered from the 2023 FAISS index and cleaned: 8 duplicates removed, broken characters fixed, outdated limits and wrong chapter labels corrected, informal answers rewritten. Every change is listed in [`data/CLEANING_REPORT.md`](data/CLEANING_REPORT.md) |
| Notes on current rules | 13 | Cover what the dataset missed: who counts as a consumer, consumer rights, where to file, fees, e-Jagriti, the helpline, the CCPA. Checked against the Act text and official sources |

**Retrieval** combines keyword search (BM25 with light stemming, plus a small synonym map so "fake" finds "spurious" and "ad" finds "advertisement") with [WordLlama](https://github.com/dleemiller/WordLlama) embeddings, using reciprocal rank fusion. WordLlama is a 30 MB static embedding model that runs on numpy. The original sentence-transformers + FAISS stack needs PyTorch and about 1 GB of RAM, which doesn't fit on a free 512 MB server. With a few hundred passages, exact search takes under a millisecond.

**Generation** works with any OpenAI-compatible API (Groq by default). Models are tried in order, and a model that is rate-limited or failing is skipped for a minute. The system prompt only allows answers from the numbered sources, requires inline citations, and always includes the post-2019 updates.

## Evaluation

There are 40 held-out questions written the way a non-lawyer would ask them, none of them copied from the knowledge base ([`scripts/eval_questions.json`](scripts/eval_questions.json)). A question counts as a hit if a passage from a correct section is returned.

| Method | hit@1 | hit@3 | MRR |
|---|---|---|---|
| Keyword (BM25) | 62% | 82% | 0.74 |
| Embeddings | 60% | 88% | 0.73 |
| **Hybrid** | 62% | **95%** | **0.79** |

The answer step gets the top 6 passages, so hit@3 is the number that matters most. Two caveats: the set is small, and it was used while tuning the synonym map and the scope threshold, so treat these numbers as indicative. Out-of-scope detection without an LLM is weak (5 of 8 unrelated questions declined). In AI mode, the model handles scope. Run `python scripts/evaluate.py` to reproduce; CI runs it on every push.

## From thesis to live tool

This started as a final-year project at Sri Venkateswara College of Engineering by **Adithya Vikas A, Aparajitha P, Aravindhan S S and R. K. Kapilavani**. The paper proposed a QLoRA-fine-tuned Mistral-7B combined with RAG over Consumer Protection Act Q&A pairs. It reported ROUGE-1 rising from 0.69 (QLoRA only) to 0.84 (QLoRA + RAG). The 2023 prototype code is preserved in [`research/2023-prototype`](research/2023-prototype).

Rebuilding it as a public tool meant a few changes:

| 2023 prototype | Live version (2026) |
|---|---|
| Fine-tuned Mistral-7B (needs a GPU) | Hosted open-weight model through an OpenAI-compatible API; grounding comes from retrieval, so no fine-tune is needed |
| 184 generated Q&A pairs covering ss. 54–107 | Full Act text (ss. 1–107) + 176 cleaned Q&A pairs + current-rules notes |
| LangChain + FAISS + sentence-transformers | BM25 + WordLlama hybrid in numpy (fits in 512 MB) |
| Separate Flask servers for chat and Whisper transcription | One FastAPI service; speech uses the browser's built-in APIs |
| Answers rendered as raw HTML | Escaped, minimal Markdown rendering |
| No citations shown | Clickable citations with the source text |

The paper's QLoRA results are reported in the paper. The fine-tuned weights are not part of this repository.

## Run it locally

Requires Python 3.11+.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # optional: add OPENAI_API_KEY for AI answers
uvicorn app.main:app --reload
```

Open http://localhost:8000. Without a key, it runs in search mode.

```bash
pytest                      # 15 tests: data integrity, retrieval, AI mode (mocked), API
python scripts/evaluate.py  # retrieval benchmark
python scripts/ingest_act.py path/to/act.pdf   # rebuild the Act passages (needs tesseract for the scanned PDF)
```

## Deploy

One Docker service on Render's free tier serves both the page and the API. See [DEPLOY.md](DEPLOY.md).

## Project layout

```
app/            FastAPI service: retrieval, answer generation, LLM client
app/data/       Knowledge base (Act passages, cleaned Q&A, notes)
web/            Chat interface (plain HTML/CSS/JS, no build step)
scripts/        Act ingestion (OCR), retrieval evaluation
tools/          Dataset recovery and cleaning
research/       The original 2023 prototype
tests/          pytest suite
```

## Limitations

- JURIS explains the law in general terms. **It is not legal advice.**
- The Act text comes from OCR, and occasional character errors remain. The source panel links to the official PDF.
- Rules made under the Act (e-commerce rules, mediation rules and others) are only partly covered.
- Free hosting sleeps after 15 minutes without traffic, so the first request after that takes about a minute.
