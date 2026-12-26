"""The conversation between a person, the language model and the authorised tools."""

import logging
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

import anthropic

from bankguard.assistant.grounding import known_values, unverified
from bankguard.assistant.prompts import CORRECTION, PROMPT_VERSION, SYSTEM
from bankguard.assistant.tools import TOOLS, Services, execute
from bankguard.assistant.trace import TraceLog
from bankguard.core.config import AssistantSettings
from bankguard.core.exceptions import AssistantError

logger = logging.getLogger(__name__)

# Each question needs a few calls. The limit stops a loop, and its cost.
MAX_CALLS = 8
FALLBACK_BETA = "server-side-fallback-2026-07-01"
REFUSED = "No puedo ayudar con esa petición. Puedo responder sobre el fraude y el modelo."
CUT = "\n\n_La respuesta se ha cortado por su longitud. Prueba con una pregunta más concreta._"


@dataclass(frozen=True)
class Step:
    """A tool that was used to answer."""

    tool: str
    arguments: dict[str, Any]
    result: str
    is_error: bool
    seconds: float


@dataclass
class Reply:
    """An answer, with everything needed to check it."""

    identifier: str
    text: str
    steps: list[Step]
    unverified: list[str]
    outcome: str  # answered | refused | cut
    model: str
    corrected: bool = False
    usage: dict[str, int] = field(default_factory=dict)


@dataclass
class Conversation:
    """The messages, which are only added to, and the figures that the tools have returned."""

    identifier: str = field(default_factory=lambda: uuid.uuid4().hex)
    messages: list[dict[str, Any]] = field(default_factory=list)
    known: set[float] = field(default_factory=set)


class Assistant:
    """Answers questions with the authorised tools."""

    def __init__(
        self,
        settings: AssistantSettings,
        services: Services,
        trace: TraceLog,
        client: Any = None,  # noqa: ANN401
    ) -> None:
        """Prepare the client of the Claude API.

        Without a key in the settings, the library looks for the usual credentials.

        Raises:
            AssistantError: If there are no credentials.
        """
        self._settings = settings
        self._services = services
        self._trace = trace
        self._tools = [tool.definition() for tool in TOOLS]
        if client is None:
            key = settings.api_key.get_secret_value() if settings.api_key else None
            try:
                client = anthropic.Anthropic(api_key=key, timeout=120)
            except anthropic.AnthropicError as exc:
                raise AssistantError("There are no credentials for the Claude API") from exc
        self._client = client

    def ask(self, conversation: Conversation, question: str) -> Reply:
        """Answer a question and record how.

        If something fails, the conversation stays as it was before the question.

        Raises:
            AssistantError: If the language model does not answer.
        """
        before = len(conversation.messages)
        started = time.perf_counter()
        steps: list[Step] = []
        # A figure of the question may be repeated, for example to correct it.
        known = conversation.known | known_values(question)
        conversation.messages.append({"role": "user", "content": question})
        try:
            reply = self._answer(conversation, known, steps)
        except AssistantError as exc:
            del conversation.messages[before:]
            self._record(conversation, question, started, {"outcome": "error", "error": str(exc)})
            raise
        if reply.outcome != "answered":
            # An incomplete turn cannot be continued.
            del conversation.messages[before:]
        conversation.known |= known
        self._record(conversation, question, started, asdict(reply))
        return reply

    def _answer(self, conversation: Conversation, known: set[float], steps: list[Step]) -> Reply:
        reply = Reply(uuid.uuid4().hex, "", steps, [], "answered", self._settings.model)
        for _ in range(MAX_CALLS):
            response = self._call(conversation.messages)
            reply.model = response.model
            self._add_usage(reply, response.usage)
            reason = response.stop_reason
            if reason == "schema_enforcement_failed":
                continue  # Its content must be discarded. Asking again can work.
            if reason == "refusal":
                reply.text, reply.outcome = REFUSED, "refused"
                return reply
            # The whole content goes back: it includes the blocks of reasoning.
            conversation.messages.append({"role": "assistant", "content": response.content})
            if reason == "tool_use":
                results = self._run_tools(response.content, known, steps)
                conversation.messages.append({"role": "user", "content": results})
                continue
            if reason == "pause_turn":
                continue
            reply.text = "\n\n".join(
                block.text for block in response.content if block.type == "text"
            ).strip()
            reply.unverified = unverified(reply.text, known)
            if reason == "max_tokens":
                reply.text, reply.outcome = reply.text + CUT, "cut"
                return reply
            if not reply.text:
                raise AssistantError("The language model returned an empty answer")
            if reply.unverified and not reply.corrected:
                reply.corrected = True
                message = CORRECTION.format(figures="; ".join(reply.unverified))
                conversation.messages.append({"role": "user", "content": message})
                continue
            return reply
        raise AssistantError(f"No answer after {MAX_CALLS} calls to the language model")

    def _run_tools(
        self, content: list[Any], known: set[float], steps: list[Step]
    ) -> list[dict[str, Any]]:
        results = []
        for block in content:
            if block.type != "tool_use":
                continue
            started = time.perf_counter()
            outcome = execute(self._services, block.name, block.input)
            seconds = round(time.perf_counter() - started, 3)
            steps.append(
                Step(block.name, dict(block.input), outcome.content, outcome.is_error, seconds)
            )
            known |= known_values(outcome.data) | known_values(block.input)
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": outcome.content,
                    "is_error": outcome.is_error,
                }
            )
        return results

    def _call(self, messages: list[dict[str, Any]]) -> Any:  # noqa: ANN401
        try:
            return self._client.beta.messages.create(
                model=self._settings.model,
                max_tokens=self._settings.max_tokens,
                system=SYSTEM,
                messages=messages,
                tools=self._tools,
                output_config={"effort": self._settings.effort},
                cache_control={"type": "ephemeral"},
                # If a safety filter declines a question, another model may answer it.
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except anthropic.AuthenticationError as exc:
            raise AssistantError("The Claude API rejects the credentials") from exc
        except anthropic.RateLimitError as exc:
            raise AssistantError("The Claude API has reached its usage limit") from exc
        except anthropic.APIConnectionError as exc:
            raise AssistantError("The Claude API does not answer") from exc
        except anthropic.APIStatusError as exc:
            raise AssistantError(f"The Claude API failed with status {exc.status_code}") from exc
        except (anthropic.AnthropicError, TypeError) as exc:
            # The library raises TypeError when it finds no credentials at the first call.
            raise AssistantError("There are no valid credentials for the Claude API") from exc

    @staticmethod
    def _add_usage(reply: Reply, usage: Any) -> None:  # noqa: ANN401
        for name in (
            "input_tokens",
            "output_tokens",
            "cache_read_input_tokens",
            "cache_creation_input_tokens",
        ):
            reply.usage[name] = reply.usage.get(name, 0) + (getattr(usage, name, None) or 0)

    def _record(
        self, conversation: Conversation, question: str, started: float, result: dict[str, Any]
    ) -> None:
        seconds = round(time.perf_counter() - started, 2)
        self._trace.write(
            {
                "conversation": conversation.identifier,
                "prompt": PROMPT_VERSION,
                "question": question,
                "seconds": seconds,
            }
            | result
        )
        logger.info("Answer in %s s: %s", seconds, result["outcome"])
