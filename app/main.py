"""JURIS.AI web service: serves the chat page and the /api endpoints."""
from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .answer import LANGUAGES, SUGGESTIONS, answer_question
from .config import WEB_DIR, get_settings
from .llm import LLMClient
from .retrieval import Embedder, Retriever, load_passages

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("juris")

state: dict = {}


def build_state(settings=None) -> dict:
    settings = settings or get_settings()
    embedder = Embedder.load() if settings.use_embeddings else None
    retriever = Retriever(load_passages(), embedder)
    llm = LLMClient(settings) if settings.llm_enabled else None
    log.info("Loaded %d passages; retrieval=%s; AI=%s", len(retriever.passages), retriever.mode,
             "on" if llm else "off")
    return {"settings": settings, "retriever": retriever, "llm": llm, "hits": defaultdict(deque),
            "lock": threading.Lock()}


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not state:
        state.update(build_state())
    yield


app = FastAPI(title="JURIS.AI", version="2.0", lifespan=lifespan, docs_url="/api/docs",
              openapi_url="/api/openapi.json")

_cors = get_settings().cors_origins
if _cors:
    app.add_middleware(CORSMiddleware, allow_origins=_cors, allow_methods=["*"], allow_headers=["*"])


class Turn(BaseModel):
    role: str
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    history: list[Turn] = Field(default_factory=list, max_length=20)
    language: str = "en"


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "?")


def _rate_limit(request: Request) -> None:
    limit = state["settings"].chat_rate_per_minute
    if limit <= 0:
        return
    now = time.monotonic()
    with state["lock"]:
        q = state["hits"][_client_ip(request)]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(429, "You're sending messages quickly — please wait a minute and try again.")
        q.append(now)


@app.get("/api/health")
def health():
    r: Retriever = state["retriever"]
    return {
        "status": "ok",
        "mode": "ai" if state["llm"] else "retrieval",
        "retrieval": r.mode,
        "passages": len(r.passages),
        "act_sections": len({p.section for p in r.passages if p.kind == "act"}),
        "languages": LANGUAGES if state["llm"] else {"en": "English"},
        "suggestions": SUGGESTIONS,
    }


@app.post("/api/chat")
def chat(req: ChatRequest, request: Request):
    _rate_limit(request)
    message = req.message.strip()
    if not message:
        raise HTTPException(422, "Please type a question.")
    language = req.language if req.language in LANGUAGES else "en"
    ans = answer_question(message, state["retriever"], state["llm"],
                          [t.model_dump() for t in req.history], language)
    return {"answer": ans.text, "mode": ans.mode, "model": ans.model, "sources": ans.sources,
            "in_scope": ans.in_scope, "notice": ans.notice}


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB_DIR / "index.html")


app.mount("/", StaticFiles(directory=WEB_DIR), name="web")
