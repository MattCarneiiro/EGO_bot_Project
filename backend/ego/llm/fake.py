from ego.llm.base import LLMResponse, Message, ToolSpec


class FakeProvider:
    """Provedor determinístico para desenvolvimento sem chave e para testes.

    Por padrão ecoa a última mensagem do usuário. Em testes, passe
    `script` com as respostas que devem sair, em ordem.
    """

    name = "fake"

    def __init__(self, model: str = "fake", script: list[LLMResponse] | None = None) -> None:
        self.model = model
        self.script = list(script or [])
        self.calls: list[list[Message]] = []
        self.systems: list[str | None] = []

    def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        tools: list[ToolSpec] | None = None,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        self.calls.append(list(messages))
        self.systems.append(system)
        if self.script:
            return self.script.pop(0)
        last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")
        # Responde ao último parágrafo (a pergunta) e cita o primeiro trecho, se houver.
        question = last_user.rsplit("\n\n", 1)[-1]
        cite = " [1]" if "[1]" in last_user else ""
        return LLMResponse(text=f"[fake] {question}{cite}")
