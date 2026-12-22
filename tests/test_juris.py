import json
import re

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.answer import answer_question
from app.config import DATA_DIR, Settings
from app.llm import LLMClient
from app.retrieval import Retriever, load_passages


@pytest.fixture(scope="module")
def retriever():
    return Retriever(load_passages(), embedder=None)  # keyword-only: fast and deterministic


def mock_llm(handler, models=("model-a", "model-b")):
    settings = Settings(api_key="test", base_url="https://llm.test/v1", models=list(models))
    return LLMClient(settings, transport=httpx.MockTransport(handler))


def reply(text):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


# ---------- data ----------
def test_qa_dataset_is_clean():
    rows = json.loads((DATA_DIR / "qa_pairs.json").read_text(encoding="utf-8"))
    assert len(rows) == 176
    assert len({r["id"] for r in rows}) == len(rows)
    blob = json.dumps(rows, ensure_ascii=False)
    assert "â€" not in blob and "â‚¹" not in blob
    assert not re.search(r"Chapter VII, Section 8[2-7]", blob)
    assert all(r["section"] for r in rows)


def test_act_has_every_section():
    rows = json.loads((DATA_DIR / "act_sections.json").read_text(encoding="utf-8"))
    assert sorted({r["section"] for r in rows}) == list(range(1, 108))
    assert all(r["text"].strip() for r in rows)


# ---------- retrieval ----------
@pytest.mark.parametrize("question,section", [
    ("how long do I have to file a complaint", 69),
    ("punishment for selling spurious goods", 91),
    ("penalty for a misleading advertisement by an endorser", 21),
    ("can my case go to mediation", 37),
])
def test_keyword_search_finds_section(retriever, question, section):
    hits = retriever.search(question, k=5)
    assert section in {h.passage.section for h in hits}


def test_off_topic_is_declined(retriever):
    ans = answer_question("Write me a poem about the sea", retriever, None)
    assert not ans.in_scope and ans.sources == []


def test_jurisdiction_note_is_added(retriever):
    ans = answer_question("which commission for a 80 lakh complaint", retriever, None)
    assert any(s["id"] == "note-jurisdiction" for s in ans.sources)
    assert "₹50 lakh" in ans.text


# ---------- AI mode ----------
def test_ai_answer_marks_cited_sources(retriever):
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return reply("You have two years from the cause of action [1]. Late filing needs a good reason [2].")

    ans = answer_question("deadline to file a consumer complaint", retriever, mock_llm(handler))
    assert ans.mode == "ai" and ans.model == "model-a"
    assert [s["n"] for s in ans.sources if s["cited"]] == [1, 2]
    prompt = seen["body"]["messages"][-1]["content"]
    assert prompt.startswith("Sources:") and "[1]" in prompt
    assert "₹50 lakh" in seen["body"]["messages"][0]["content"]  # updates block always present


def test_rate_limited_model_falls_through(retriever):
    calls = []

    def handler(request):
        model = json.loads(request.content)["model"]
        calls.append(model)
        return httpx.Response(429) if model == "model-a" else reply("Answer [1].")

    ans = answer_question("deadline to file a consumer complaint", retriever, mock_llm(handler))
    assert calls == ["model-a", "model-b"] and ans.model == "model-b"


def test_provider_failure_falls_back_to_retrieval(retriever):
    ans = answer_question("deadline to file a consumer complaint", retriever,
                          mock_llm(lambda r: httpx.Response(401)))
    assert ans.mode == "retrieval" and ans.notice
    assert any(s["cited"] for s in ans.sources)


def test_language_is_passed_to_model(retriever):
    seen = {}

    def handler(request):
        seen["system"] = json.loads(request.content)["messages"][0]["content"]
        return reply("उत्तर [1]")

    answer_question("deadline to file a consumer complaint", retriever, mock_llm(handler), language="hi")
    assert "Write the answer in Hindi" in seen["system"]


# ---------- API ----------
@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("USE_EMBEDDINGS", "false")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("CHAT_RATE_PER_MINUTE", "3")
    main.state.clear()
    main.state.update(main.build_state())
    with TestClient(main.app) as c:
        yield c
    main.state.clear()


def test_health_and_page(client):
    h = client.get("/api/health").json()
    assert h["mode"] == "retrieval" and h["act_sections"] == 107
    page = client.get("/")
    assert page.status_code == 200 and "JURIS" in page.text
    assert client.get("/app.js").status_code == 200


def test_chat_endpoint_and_validation(client):
    r = client.post("/api/chat", json={"message": "What is the limitation period for a complaint?"})
    body = r.json()
    assert r.status_code == 200 and body["mode"] == "retrieval" and body["sources"]
    assert client.post("/api/chat", json={"message": ""}).status_code == 422
    assert client.post("/api/chat", json={"message": "x" * 1001}).status_code == 422


def test_rate_limit(client):
    codes = [client.post("/api/chat", json={"message": "refund for defective goods"}).status_code for _ in range(4)]
    assert codes[:3] == [200, 200, 200] and codes[3] == 429
