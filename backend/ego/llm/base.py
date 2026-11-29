"""Contrato comum entre o EGO e qualquer provedor de IA.

O resto do sistema só conversa com estes tipos. Cada provedor traduz
de/para o formato da própria API. O loop de ferramentas (chamar tool,
devolver resultado, chamar de novo) fica nos serviços, não aqui, para
funcionar igual em qualquer provedor.
"""

from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field


class ToolSpec(BaseModel):
    name: str
    description: str
    # JSON Schema do objeto de argumentos.
    parameters: dict[str, Any] = Field(default_factory=lambda: {"type": "object", "properties": {}})


class ToolCall(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class Message(BaseModel):
    role: Literal["user", "assistant", "tool"]
    content: str = ""
    # assistant: ferramentas que o modelo pediu para chamar.
    tool_calls: list[ToolCall] = Field(default_factory=list)
    # tool: a qual chamada este resultado responde.
    tool_call_id: str | None = None
    tool_name: str | None = None
    # Resposta crua do provedor, reenviada quando ele exige (ex.: assinaturas
    # de raciocínio do Gemini). Nunca é serializada para fora.
    raw: Any = Field(default=None, exclude=True)


class LLMResponse(BaseModel):
    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    raw: Any = Field(default=None, exclude=True)

    def as_message(self) -> Message:
        return Message(
            role="assistant", content=self.text, tool_calls=self.tool_calls, raw=self.raw
        )


class LLMError(RuntimeError):
    pass


class LLMProvider(Protocol):
    name: str
    model: str

    def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        tools: list[ToolSpec] | None = None,
        max_tokens: int = 2048,
    ) -> LLMResponse: ...
