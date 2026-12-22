# Original research prototype (2023)

This is the code from the final-year project behind the paper *JURIS.AI: A Legal Assistant for Understanding the Consumer Protection Act, 2019* (IJCRT, Vol. 13, Issue 9, Sept 2025). The authors are Adithya Vikas A, Aparajitha P, Aravindhan S S and R. K. Kapilavani, Department of CSE, Sri Venkateswara College of Engineering. It is kept here for reference. The live app is in `app/` and `web/`.

| Folder | What it is |
|---|---|
| `2023-prototype/frontend/` | The original jQuery/Bootstrap chat page. It posted messages to a local chat server (port 5000) and recordings to a Whisper transcription server (port 5001). Those servers are not included. |
| `2023-prototype/rag/RAG.ipynb` | The retrieval notebook: LangChain, FAISS and `all-MiniLM-L6-v2` embeddings over the Q&A pairs. |
| `../data/sectionsQA.recovered.json` | The 184 Q&A pairs, recovered from the saved FAISS docstore. The original JSON file was not in the archive, so `tools/read_docstore.py` read it with a restricted unpickler that never runs code. |
| `2023-prototype/fine-tuning/qlora_setup.ipynb` | Environment setup for QLoRA fine-tuning with Unsloth on a local GTX 1650. The run stops on a missing `triton` package, which Unsloth doesn't support on Windows. The paper's fine-tuning results come from separate training runs. |

Notebook outputs were cleared before publishing. The FAISS index files (`index.faiss`, `index.pkl`) are left out: loading a pickle can run arbitrary code, and the same data is in `data/sectionsQA.recovered.json`.

The cleaned version of the dataset used by the live app is `app/data/qa_pairs.json`. Every change made to it is listed in `data/CLEANING_REPORT.md`.
