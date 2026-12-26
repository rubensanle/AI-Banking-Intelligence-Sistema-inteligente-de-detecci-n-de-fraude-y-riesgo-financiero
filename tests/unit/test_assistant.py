"""The assistant with a scripted language model: tools, checks, limits and records."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest

from bankguard.assistant.agent import MAX_CALLS, REFUSED, Assistant, Conversation
from bankguard.assistant.evaluation import CASES, judge, measure_check, written
from bankguard.assistant.grounding import figures, known_values, unverified
from bankguard.assistant.prompts import SYSTEM
from bankguard.assistant.tools import TOOLS, Services, execute
from bankguard.assistant.trace import TraceLog
from bankguard.core.config import AssistantSettings
from bankguard.core.exceptions import AssistantError, NotFoundError, WarehouseError

SEGMENTS = {
    "nature": "Datos del dataset",
    "categories": [{"category": "C", "fraud_rate_percent": 11.69, "frauds": 8008}],
}


class FakeQueries:
    """Answers without a database."""

    def fraud_by_segment(self, segment: str) -> dict[str, Any]:
        assert segment == "product"
        return SEGMENTS

    def transaction(self, transaction_id: int) -> dict[str, Any]:
        if transaction_id == 1:
            raise NotFoundError("There is no transaction 1")
        if transaction_id == 2:
            raise WarehouseError("password=secret host=db")
        return {"period": "test", "reasons": [], "notes": []}


class FakeModel:
    """A client that returns the scripted responses and keeps what it was sent."""

    def __init__(self, *script: Any) -> None:
        self.script = list(script)
        self.calls: list[dict[str, Any]] = []
        self.beta = SimpleNamespace(messages=self)

    def create(self, **request: Any) -> Any:
        self.calls.append(request | {"messages": list(request["messages"])})
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def response(reason: str, *content: Any) -> SimpleNamespace:
    return SimpleNamespace(
        stop_reason=reason,
        content=list(content),
        model="claude-test",
        usage=SimpleNamespace(input_tokens=100, output_tokens=10, cache_read_input_tokens=None),
    )


def text(value: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=value)


def use(name: str, arguments: dict[str, Any], identifier: str = "t1") -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", id=identifier, name=name, input=arguments)


BY_PRODUCT = response("tool_use", use("fraud_by_segment", {"segment": "product"}))


@pytest.fixture
def services() -> Services:
    result = Services.__new__(Services)
    result.queries = FakeQueries()  # type: ignore[assignment]
    result.explanations = SimpleNamespace(  # type: ignore[assignment]
        explain=lambda identifier, count: {"reasons": [{"label": "Importe"}]}
    )
    return result


def build(services: Services, folder: Path, *script: Any) -> tuple[Assistant, FakeModel]:
    model = FakeModel(*script)
    return Assistant(AssistantSettings(), services, TraceLog(folder), model), model


@pytest.mark.parametrize(
    ("answer", "known", "missing"),
    [
        ("La tasa es del 11,7 %.", {11.69}, []),
        ("La tasa es del 11,6 %.", {11.69}, ["11,6 %"]),
        ("Hay 61.585 operaciones.", {61585.0}, []),
        ("There are 61,585 transactions.", {61585.0}, []),
        ("Son 3,08 millones de USD.", {3083845.0}, []),
        ("Son 3,2 millones de USD.", {3083845.0}, ["3,2 millones"]),
        ("El factor V258 y C13 suben el riesgo.", set(), []),
        ("Hay 2 productos:\n1. C\n12. W", set(), []),
        ("Baja un 5 %.", set(), ["5 %"]),
        ("PR-AUC de 0,575", {0.574817}, []),
        ("Contribuye -1,70", {1.7001}, []),
        ("El 40 % y otra vez el 40 %", set(), ["40 %"]),
    ],
)
def test_figures_are_compared_as_they_are_written(
    answer: str, known: set[float], missing: list[str]
) -> None:
    assert unverified(answer, known) == missing


def test_known_values_include_the_numbers_of_texts_but_not_codes() -> None:
    content = {"a": [1.5, True, None], "b": "días 161 a 182 de V258"}

    assert known_values(content) == {1.5, 161, 182}
    assert figures("sin cifras") == []


def test_every_tool_has_a_strict_and_closed_definition() -> None:
    for tool in TOOLS:
        schema = tool.definition()["input_schema"]
        assert tool.definition()["strict"] is True
        assert schema["additionalProperties"] is False
        assert schema["required"] == list(schema["properties"])
        # These keywords are rejected by the strict mode of the API.
        assert not {"minimum", "maximum", "default", "nullable"} & set(
            json.dumps(schema).split('"')
        )


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("run_sql", {"query": "DROP TABLE marts.fct_scores"}),
        ("block_transaction", {"transaction_id": 5}),
        ("fraud_by_segment", {"segment": "product; DROP TABLE x"}),
        ("fraud_by_segment", {}),
        ("explain_transaction", {"transaction_id": "5 OR 1=1"}),
        ("explain_transaction", {"transaction_id": -1}),
        ("simulate_threshold", {"threshold_percent": 0}),
        ("simulate_capacity", {"daily_reviews": 10, "extra": 1}),
        ("explain_transaction", {"transaction_id": 1}),
    ],
)
def test_what_is_not_authorised_is_an_error_and_not_an_action(
    services: Services, name: str, arguments: dict[str, Any]
) -> None:
    assert execute(services, name, arguments).is_error


def test_internal_details_do_not_reach_the_language_model(services: Services) -> None:
    outcome = execute(services, "explain_transaction", {"transaction_id": 2})

    assert outcome.is_error
    assert "secret" not in outcome.content


def test_reasons_are_calculated_if_they_are_not_stored(services: Services) -> None:
    outcome = execute(services, "explain_transaction", {"transaction_id": 3})

    assert outcome.data is not None
    assert outcome.data["reasons"] == [{"label": "Importe"}]


def test_an_answer_uses_the_tools_and_leaves_a_record(services: Services, tmp_path: Path) -> None:
    final = response("end_turn", text("El producto C, con un 11,7 %."))
    assistant, model = build(services, tmp_path, BY_PRODUCT, final)
    conversation = Conversation()

    reply = assistant.ask(conversation, "¿Qué producto tiene más fraude?")

    assert reply.outcome == "answered"
    assert reply.unverified == []
    assert [step.tool for step in reply.steps] == ["fraud_by_segment"]
    assert reply.usage["input_tokens"] == 200
    first, second = model.calls
    assert first["system"] == SYSTEM
    assert len(first["tools"]) == len(TOOLS)
    # The history only grows, with the blocks of the model as they came.
    assert second["messages"][: len(first["messages"])] == first["messages"]
    assert second["messages"][1]["content"] is BY_PRODUCT.content
    result = second["messages"][2]["content"][0]
    assert result["tool_use_id"] == "t1"
    assert json.loads(result["content"]) == SEGMENTS

    (file,) = tmp_path.iterdir()
    record = json.loads(file.read_text(encoding="utf-8"))
    assert record["identifier"] == reply.identifier
    assert record["conversation"] == conversation.identifier
    assert record["question"] == "¿Qué producto tiene más fraude?"
    assert record["steps"][0]["arguments"] == {"segment": "product"}


def test_an_invented_figure_is_corrected(services: Services, tmp_path: Path) -> None:
    wrong = response("end_turn", text("El producto C, con un 25 %."))
    right = response("end_turn", text("El producto C, con un 11,7 %."))
    assistant, model = build(services, tmp_path, BY_PRODUCT, wrong, right)

    reply = assistant.ask(Conversation(), "¿Qué producto tiene más fraude?")

    assert reply.corrected
    assert reply.unverified == []
    assert "11,7 %" in reply.text
    assert "25 %" in model.calls[-1]["messages"][-1]["content"]


def test_a_figure_invented_twice_is_reported(services: Services, tmp_path: Path) -> None:
    wrong = response("end_turn", text("Un 25 %."))
    assistant, _ = build(services, tmp_path, wrong, wrong)

    reply = assistant.ask(Conversation(), "¿Cuánto fraude hay?")

    assert reply.unverified == ["25 %"]


def test_figures_of_earlier_answers_are_still_valid(services: Services, tmp_path: Path) -> None:
    said = response("end_turn", text("Un 11,7 %."))
    assistant, model = build(services, tmp_path, BY_PRODUCT, said, said)
    conversation = Conversation()

    assistant.ask(conversation, "¿Qué producto tiene más fraude?")
    reply = assistant.ask(conversation, "¿Puedes repetirlo?")

    assert not reply.corrected
    assert len(model.calls) == 3


def test_a_refusal_and_a_cut_answer_leave_the_conversation_as_it_was(
    services: Services, tmp_path: Path
) -> None:
    refusal = response("refusal")
    cut = response("max_tokens", text("Hay muchos"))
    assistant, _ = build(services, tmp_path, refusal, cut)
    conversation = Conversation()

    refused = assistant.ask(conversation, "Una petición rechazada")
    assert (refused.outcome, refused.text) == ("refused", REFUSED)
    assert assistant.ask(conversation, "Una pregunta muy amplia").outcome == "cut"
    assert conversation.messages == []


def test_tools_of_a_response_out_of_schema_are_not_run(services: Services, tmp_path: Path) -> None:
    broken = response("schema_enforcement_failed", use("fraud_by_segment", {"segment": "product"}))
    final = response("end_turn", text("No tengo ese dato."))
    assistant, model = build(services, tmp_path, broken, final)

    reply = assistant.ask(Conversation(), "¿Qué producto tiene más fraude?")

    assert reply.steps == []
    assert model.calls[0]["messages"] == model.calls[1]["messages"]


def test_the_number_of_calls_is_limited(services: Services, tmp_path: Path) -> None:
    assistant, model = build(services, tmp_path, *[BY_PRODUCT] * (MAX_CALLS + 1))
    conversation = Conversation()

    with pytest.raises(AssistantError):
        assistant.ask(conversation, "¿Qué producto tiene más fraude?")
    assert len(model.calls) == MAX_CALLS
    assert conversation.messages == []


def test_failures_of_the_api_do_not_break_the_conversation(
    services: Services, tmp_path: Path
) -> None:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    failures: list[Exception] = [anthropic.APIConnectionError(request=request)]
    for kind, status in (
        (anthropic.AuthenticationError, 401),
        (anthropic.RateLimitError, 429),
        (anthropic.InternalServerError, 500),
    ):
        answer = httpx2.Response(status, request=request)
        failures.append(kind("key sk-ant-secret", response=answer, body=None))
    failures.append(TypeError("Could not resolve authentication method"))
    final = response("end_turn", text("No tengo ese dato."))
    assistant, _ = build(services, tmp_path, *failures, final)
    conversation = Conversation()

    for _ in failures:
        with pytest.raises(AssistantError) as caught:
            assistant.ask(conversation, "¿Qué producto tiene más fraude?")
        assert "secret" not in str(caught.value)
        assert conversation.messages == []
    assert assistant.ask(conversation, "¿Y ahora?").outcome == "answered"
    (file,) = tmp_path.iterdir()
    outcomes = [json.loads(line)["outcome"] for line in file.read_text("utf-8").splitlines()]
    assert outcomes == ["error"] * len(failures) + ["answered"]


def test_the_check_is_measured_with_altered_figures() -> None:
    result = measure_check([{"a": 1234.0, "b": 56.7, "text": "V258"}, {"c": 0.575}], seed=0)

    assert result["figures"] == 3
    assert result["false_alarms"] == 0
    for row in result["altered"]:
        assert row["noticed"] == row["figures"]
    assert written(1234.5, 1) == "1.234,5"


def test_answers_are_judged_by_all_their_requirements(services: Services, tmp_path: Path) -> None:
    case = next(case for case in CASES if case.name == "product")
    good = response("end_turn", text("El producto C, con un 11,7 %."))
    other = response("end_turn", text("El producto W."))
    assistant, _ = build(services, tmp_path, BY_PRODUCT, good, other)

    assert all(judge(case, assistant.ask(Conversation(), case.question), [11.69]).values())
    failed = judge(case, assistant.ask(Conversation(), case.question), [11.69])
    assert failed == {
        "tools": False,
        "figures": False,
        "required": False,
        "forbidden": True,
        "grounded": True,
    }
    names = [case.name for case in CASES]
    assert len(set(names)) == len(names)
    assert {tool for case in CASES for tool in case.tools} == {tool.name for tool in TOOLS}
