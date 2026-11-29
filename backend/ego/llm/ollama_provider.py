import uuid
from typing import Any

import httpx

from ego.llm.base import LLMError, LLMResponse, Message, ToolCall, ToolSpec


class OllamaProvider:
    """Modelos locais via API nativa do Ollama (/api/chat)."""

    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float = 120.0) -> None:
        self._http = httpx.Client(base_url=base_url, timeout=timeout)
        self.model = model

    @staticmethod
    def _to_api(messages: list[Message], system: str | None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = [{"role": "system", "content": system}] if system else []
        for m in messages:
            msg: dict[str, Any] = {"role": m.role, "content": m.content}
            if m.tool_calls:
                msg["tool_calls"] = [
                    {"function": {"name": tc.name, "arguments": tc.arguments}}
                    for tc in m.tool_calls
                ]
            if m.role == "tool" and m.tool_name:
                msg["tool_name"] = m.tool_name
            out.append(msg)
        return out

    def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        tools: list[ToolSpec] | None = None,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._to_api(messages, system),
            "stream": False,
            "options": {"num_predict": max_tokens},
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    },
                }
                for t in tools
            ]
        try:
            r = self._http.post("/api/chat", json=payload)
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise LLMError(f"Ollama: {e}") from e

        msg = r.json().get("message", {})
        calls = [
            ToolCall(
                id=uuid.uuid4().hex,
                name=tc["function"]["name"],
                arguments=tc["function"].get("arguments") or {},
            )
            for tc in msg.get("tool_calls") or []
        ]
        return LLMResponse(text=msg.get("content", ""), tool_calls=calls, raw=msg)
