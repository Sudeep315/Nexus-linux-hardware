"""LLM provider abstractions for Local Ollama and explicit opt-in Cloud OpenAI-compatible APIs."""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

logger = logging.getLogger("nexus.agents.providers")


class ProviderError(RuntimeError):
    """Raised when an LLM provider is unreachable or returns an error."""


class OllamaClient:
    """Client for local Ollama API (/api/tags and /api/chat)."""

    def __init__(self, base_url: str, model: str, timeout_sec: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_sec = timeout_sec

    async def check_status(self) -> tuple[bool, list[str]]:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                if resp.status_code != 200:
                    return False, []
                data = resp.json()
                models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
                return True, models
        except Exception:
            return False, []

    async def chat_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "stream": False,
            "options": {"temperature": 0.1},
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_sec) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
                resp.raise_for_status()
                return resp.json()
        except Exception as exc:
            raise ProviderError(f"Ollama request failed ({self.base_url}): {exc}") from exc


class CloudOpenAIClient:
    """OpenAI-compatible client gated behind explicit user consent."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout_sec: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_sec = timeout_sec

    async def chat_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        consent_granted: bool,
    ) -> dict[str, Any]:
        if not consent_granted:
            raise ProviderError("Cloud AI transmission blocked: explicit user privacy consent has not been granted.")
        if not self.api_key:
            raise ProviderError("Cloud AI API key is not configured.")

        payload = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "temperature": 0.1,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_sec) as client:
                resp = await client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
                resp.raise_for_status()
                return resp.json()
        except Exception as exc:
            raise ProviderError(f"Cloud LLM request failed: {exc}") from exc


def parse_tool_arguments(raw_args: Any) -> dict[str, Any]:
    """Safely normalize tool call arguments returned by Ollama or OpenAI."""
    if raw_args is None:
        return {}
    if isinstance(raw_args, dict):
        return raw_args
    if isinstance(raw_args, str):
        stripped = raw_args.strip()
        if not stripped:
            return {}
        try:
            parsed = json.loads(stripped)
            return parsed if isinstance(parsed, dict) else {"raw": parsed}
        except json.JSONDecodeError:
            return {"raw": stripped}
    return {}
