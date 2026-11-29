"""Loop de ferramentas, igual para qualquer provedor.

Chama o modelo; se ele pedir ferramentas, executa, devolve os resultados
e chama de novo, até vir uma resposta em texto ou estourar o limite.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal

from ego.chat.tools import ToolBox
from ego.llm import LLMProvider, Message

GAVE_UP = (
    "Rodei {n} rodadas de busca e leitura e não consegui fechar uma resposta. "
    "Tenta reformular ou ser mais específico."
)


@dataclass
class AgentEvent:
    type: Literal["status", "answer"]
    text: str


def run_agent(
    llm: LLMProvider,
    *,
    system: str,
    messages: list[Message],
    toolbox: ToolBox,
    max_steps: int,
) -> Iterator[AgentEvent]:
    msgs = list(messages)
    for _ in range(max_steps):
        resp = llm.complete(msgs, system=system, tools=toolbox.specs)
        if not resp.tool_calls:
            yield AgentEvent("answer", resp.text.strip())
            return
        msgs.append(resp.as_message())
        for call in resp.tool_calls:
            result = toolbox.run(call)
            yield AgentEvent("status", result.status)
            msgs.append(
                Message(
                    role="tool",
                    tool_call_id=call.id,
                    tool_name=call.name,
                    content=result.output,
                )
            )
    yield AgentEvent("answer", GAVE_UP.format(n=max_steps))
