"""Minimal client for any OpenAI-compatible chat API (Groq by default).

Tries each configured model in order. A model that fails with a rate limit, a missing
model or a server error is skipped for a minute, so free-tier limits on one model fall
through to the next instead of breaking the chat.
"""
from __future__ import annotations

import logging
import threading
import time

import httpx

from .config import Settings

log = logging.getLogger("juris.llm")


class LLMUnavailable(RuntimeError):
    pass


class LLMClient:
    COOLDOWN_SECONDS = 60

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        self._cooldown: dict[str, float] = {}
        self._lock = threading.Lock()
        self._http = httpx.Client(
            base_url=settings.base_url,
            headers={"Authorization": f"Bearer {settings.api_key}"},
            timeout=settings.llm_timeout,
            transport=transport,
        )

    def _available(self) -> list[str]:
        now = time.monotonic()
        with self._lock:
            ready = [m for m in self.settings.models if self._cooldown.get(m, 0) <= now]
        return ready or list(self.settings.models)  # all cooling down: try anyway

    def _cool(self, model: str) -> None:
        with self._lock:
            self._cooldown[model] = time.monotonic() + self.COOLDOWN_SECONDS

    def chat(self, messages: list[dict], max_tokens: int = 900) -> tuple[str, str]:
        """Return (text, model). Raises LLMUnavailable if every model fails."""
        last_error = "no models configured"
        for model in self._available():
            body = {"model": model, "messages": messages, "temperature": 0.2,
                    "max_tokens": max_tokens}
            if "gpt-oss" in model and self.settings.reasoning_effort:
                body["reasoning_effort"] = self.settings.reasoning_effort
            try:
                resp = self._http.post("/chat/completions", json=body)
            except httpx.HTTPError as exc:
                last_error = f"{model}: {exc.__class__.__name__}"
                self._cool(model)
                continue
            if resp.status_code == 200:
                try:
                    text = resp.json()["choices"][0]["message"]["content"] or ""
                except (KeyError, IndexError, ValueError):
                    text = ""
                if text.strip():
                    return text.strip(), model
                last_error = f"{model}: empty reply"
                continue
            last_error = f"{model}: HTTP {resp.status_code}"
            if resp.status_code in (401, 403):
                raise LLMUnavailable("The AI provider rejected the API key.")
            if resp.status_code in (404, 408, 409, 429) or resp.status_code >= 500:
                self._cool(model)
            log.warning("LLM call failed: %s %s", last_error, resp.text[:200])
        raise LLMUnavailable(last_error)
