"""Native JAZ protocol, model and REPL. No ambient tools or Python execution."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from ...identity import canonical_json
from .session import _Session


def invoke(session: _Session, task: str, instructions: str) -> None:
    import jaz  # type: ignore[import-untyped]

    remaining = session.explorer.max_turns - len(session.turns)
    if remaining <= 0:
        raise RuntimeError("JAZ turn limit reached")

    class AgentModel(jaz.llm.BaseLLM):
        def complete(self, messages: list[dict[str, Any]]) -> Any:
            reply = session.explorer.model.complete(
                messages, session.ledger, before_send=session.begin
            )
            return jaz.llm.LLMResponse(content=reply.text, cost_usd=reply.cost_usd)

    class Protocol(jaz.protocol.BaseProtocol):
        @property
        def response_format_description(self) -> str:
            return instructions

        def parse(self, llm_response: Any) -> str:
            return llm_response.content or ""

        def render_observation(self, exec_result: Any) -> list[dict[str, Any]]:
            return [{"role": "user", "content": exec_result.output}]

        def render_initial_message_list(
            self, inputs: Mapping[str, Any], scope: Mapping[str, Any], repl: Any, **kwargs: Any
        ) -> list[dict[str, Any]]:
            prompt = canonical_json(
                {
                    "task": task,
                    "available": tuple(session.explorer.knowledge),
                    "experiment": session.explorer.experiment_id,
                }
            )
            messages = [
                {"role": "system", "content": instructions},
                {"role": "user", "content": prompt},
            ]
            for turn in session.turns:
                messages.append({"role": "assistant", "content": turn["command"]})
                messages.append({"role": "user", "content": canonical_json(turn["observation"])})
            return messages

    class CommandREPL(jaz.repl.BaseREPL):
        @property
        def description(self) -> str:
            return instructions

        @property
        def repl_history_description(self) -> None:
            return None

        def initialize(self, *args: Any, **kwargs: Any) -> _Session:
            return session

        def get_namespace(self, state: _Session) -> Mapping[str, Any]:
            return {}

        def add_to_namespace(self, state: _Session, entries: dict[str, object]) -> None:
            if entries:
                raise PermissionError("JAZ namespace is closed")

        def drop_from_namespace(
            self, state: _Session, names: Iterable[str], allow_missing: Iterable[str] = ()
        ) -> None:
            if tuple(names):
                raise PermissionError("JAZ namespace is closed")

        def update_repl_history(self, state: _Session, llm_response: Any, exec_result: Any) -> None:
            # The durable journal is updated atomically in execute().
            return None

        def exec(self, state: _Session, src: str, code_id: str) -> Any:
            done, observation = state.execute(src)
            if done:
                return jaz.repl.Return(observation["proposal"])
            return jaz.repl.Continue(canonical_json(observation))

    settings = jaz.ConfigOverride(
        llm=AgentModel(retry_policy={"max_retries": 0}), protocol=Protocol(), repl=CommandREPL()
    )
    jaz.invoke(settings, jaz.hooks.IterationLimit(remaining), task=task)
