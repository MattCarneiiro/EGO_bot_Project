import uuid
from typing import Any

from ego.llm.base import LLMError, LLMResponse, Message, ToolCall, ToolSpec


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str) -> None:
        try:
            from google import genai
            from google.genai import types
        except ImportError as e:  # pragma: no cover
            raise LLMError("Instale o extra: uv sync --extra gemini") from e
        if not api_key:
            raise LLMError("EGO_GEMINI_API_KEY não configurada.")
        self._client = genai.Client(api_key=api_key)
        self._types = types
        self.model = model

    def _to_api(self, messages: list[Message]) -> list[Any]:
        t = self._types
        contents: list[Any] = []
        prev_role: str | None = None
        for m in messages:
            is_batch_continuation = m.role == "tool" and prev_role == "tool"
            prev_role = m.role
            if m.role == "assistant":
                # Reenvia o conteúdo original quando existe: o Gemini exige as
                # assinaturas de raciocínio junto das chamadas de função.
                if m.raw is not None:
                    contents.append(m.raw)
                    continue
                parts = [t.Part.from_text(text=m.content)] if m.content else []
                parts += [
                    t.Part(function_call=t.FunctionCall(name=tc.name, args=tc.arguments))
                    for tc in m.tool_calls
                ]
                contents.append(t.Content(role="model", parts=parts))
            elif m.role == "tool":
                part = t.Part.from_function_response(
                    name=m.tool_name or "tool", response={"result": m.content}
                )
                # Resultados consecutivos de ferramentas vão no mesmo Content.
                if is_batch_continuation:
                    contents[-1].parts.append(part)
                else:
                    contents.append(t.Content(role="user", parts=[part]))
            else:
                contents.append(t.Content(role="user", parts=[t.Part.from_text(text=m.content)]))
        return contents

    def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        tools: list[ToolSpec] | None = None,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        t = self._types
        config = t.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=max_tokens,
            automatic_function_calling=t.AutomaticFunctionCallingConfig(disable=True),
            tools=[
                t.Tool(
                    function_declarations=[
                        t.FunctionDeclaration(
                            name=s.name,
                            description=s.description,
                            parameters_json_schema=s.parameters,
                        )
                        for s in tools
                    ]
                )
            ]
            if tools
            else None,
        )
        try:
            resp = self._client.models.generate_content(
                model=self.model, contents=self._to_api(messages), config=config
            )
        except Exception as e:
            raise LLMError(f"Gemini: {e}") from e

        calls = [
            ToolCall(id=fc.id or uuid.uuid4().hex, name=fc.name, arguments=dict(fc.args or {}))
            for fc in (resp.function_calls or [])
        ]
        text = ""
        content = resp.candidates[0].content if resp.candidates else None
        if content and content.parts:
            text = "".join(p.text for p in content.parts if getattr(p, "text", None))
        return LLMResponse(text=text, tool_calls=calls, raw=content)
