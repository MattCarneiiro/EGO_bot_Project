import logging
import time
import uuid
from typing import Any

import httpx

from ego.llm.base import LLMError, LLMResponse, Message, ToolCall, ToolSpec

# Ids que nós geramos (quando o Gemini não manda um) não voltam para a API.
GENERATED_ID_PREFIX = "ego-"

# Erros temporários (limite de uso, sobrecarga): tenta de novo com espera crescente.
RETRYABLE_CODES = {429, 500, 502, 503, 504}
RETRY_WAITS_S = (2, 5, 10)
# Depois de cair no reserva, fica nele por este tempo antes de tentar o principal de novo.
PRIMARY_COOLDOWN_S = 300
# Com reserva configurado, o principal tem só uma tentativa com este limite.
PRIMARY_TIMEOUT_S = 30

log = logging.getLogger(__name__)


def _is_temporary(e: Exception) -> bool:
    """Erro que pode passar sozinho: sobrecarga, limite de uso ou demora demais."""
    return getattr(e, "code", None) in RETRYABLE_CODES or isinstance(e, httpx.TimeoutException)


def _friendly(e: Exception) -> str:
    if isinstance(e, httpx.TimeoutException):
        return "o modelo demorou demais para responder; tente de novo."
    code = getattr(e, "code", None)
    if code == 503:
        return "o modelo está sobrecarregado no momento; tente de novo em instantes."
    if code == 429:
        return "limite de uso da chave atingido; espere um pouco ou confira sua cota."
    if code in (401, 403):
        return "chave inválida ou sem permissão (confira EGO_GEMINI_API_KEY)."
    if code == 404:
        return f"modelo não encontrado (confira EGO_LLM_MODEL). Detalhe: {e}"
    return str(e)


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str,
        fallback_model: str | None = None,
        timeout_s: float = 90.0,
    ) -> None:
        try:
            from google import genai
            from google.genai import types
        except ImportError as e:  # pragma: no cover
            raise LLMError("Instale o extra: uv sync --extra gemini") from e
        if not api_key:
            raise LLMError("EGO_GEMINI_API_KEY não configurada.")
        # Sem timeout, uma chamada travada congelaria o chat para sempre.
        self._client = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000))
        )
        self._types = types
        self.model = model
        self.fallback_model = fallback_model if fallback_model != model else None
        self._sleep = time.sleep  # trocáveis nos testes
        self._clock = time.monotonic
        self._primary_down_until = 0.0

    def _generate(
        self,
        model: str,
        contents: list[Any],
        config: Any,
        waits: tuple[int, ...] = RETRY_WAITS_S,
    ) -> Any:
        """Chama a API, tentando de novo em erros temporários com espera crescente."""
        for attempt, wait in enumerate((*waits, None), start=1):
            try:
                return self._client.models.generate_content(
                    model=model, contents=contents, config=config
                )
            except Exception as e:
                if wait is None or not _is_temporary(e):
                    raise
                log.warning(
                    "Gemini %s em %s (tentativa %d), tentando de novo em %ss",
                    getattr(e, "code", None),
                    model,
                    attempt,
                    wait,
                )
                self._sleep(wait)
        raise AssertionError("inalcançável")  # pragma: no cover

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
                # Devolve o id da chamada quando foi o Gemini que o criou.
                call_id = m.tool_call_id
                if call_id and call_id.startswith(GENERATED_ID_PREFIX):
                    call_id = None
                part = t.Part(
                    function_response=t.FunctionResponse(
                        id=call_id, name=m.tool_name or "tool", response={"result": m.content}
                    )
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
        contents = self._to_api(messages)
        # Principal caiu há pouco: vai direto no reserva, sem repetir a espera.
        if self.fallback_model and self._clock() < self._primary_down_until:
            try:
                resp = self._generate(self.fallback_model, contents, config)
            except Exception as e:
                raise LLMError(f"Gemini: {_friendly(e)}") from e
            return self._parse(resp)
        try:
            if self.fallback_model:
                # Com reserva, não vale insistir: uma tentativa curta e, se falhar, reserva.
                primary_cfg = config.model_copy(
                    update={
                        "http_options": self._types.HttpOptions(timeout=PRIMARY_TIMEOUT_S * 1000)
                    }
                )
                resp = self._generate(self.model, contents, primary_cfg, waits=())
            else:
                resp = self._generate(self.model, contents, config)
        except Exception as e:
            # Modelo principal sobrecarregado mesmo após as tentativas: usa o reserva.
            if self.fallback_model and _is_temporary(e):
                log.warning(
                    "Gemini %s indisponível; usando %s por %d min",
                    self.model,
                    self.fallback_model,
                    PRIMARY_COOLDOWN_S // 60,
                )
                self._primary_down_until = self._clock() + PRIMARY_COOLDOWN_S
                try:
                    resp = self._generate(self.fallback_model, contents, config)
                except Exception as e2:
                    raise LLMError(f"Gemini: {_friendly(e2)}") from e2
            else:
                raise LLMError(f"Gemini: {_friendly(e)}") from e
        return self._parse(resp)

    def _parse(self, resp: Any) -> LLMResponse:
        calls = [
            ToolCall(
                id=fc.id or GENERATED_ID_PREFIX + uuid.uuid4().hex,
                name=fc.name,
                arguments=dict(fc.args or {}),
            )
            for fc in (resp.function_calls or [])
        ]
        text = ""
        content = resp.candidates[0].content if resp.candidates else None
        if content and content.parts:
            # Partes de "pensamento" do modelo não fazem parte da resposta.
            text = "".join(
                p.text for p in content.parts if getattr(p, "text", None) and not p.thought
            )
        if not text and not calls:
            reason = resp.candidates[0].finish_reason if resp.candidates else None
            block = getattr(resp.prompt_feedback, "block_reason", None)
            if block or (reason and str(reason) not in ("FinishReason.STOP", "STOP")):
                raise LLMError(f"Gemini não respondeu (motivo: {block or reason}).")
        return LLMResponse(text=text, tool_calls=calls, raw=content)
