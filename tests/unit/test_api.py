"""The API without a database or a language model."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from bankguard.api.main import Conversations, RateLimit, create_app
from bankguard.core.config import ApiSettings, Settings
from bankguard.core.exceptions import ConfigurationError, NotFoundError, WarehouseError
from bankguard.services.queries import Queries

TOKEN = "a-token-only-for-tests"  # noqa: S105


def answer(text: str) -> SimpleNamespace:
    block = SimpleNamespace(type="text", text=text)
    usage = SimpleNamespace(input_tokens=1, output_tokens=1)
    return SimpleNamespace(stop_reason="end_turn", content=[block], model="test", usage=usage)


class FakeModel:
    """Always gives the same answer."""

    def __init__(self) -> None:
        self.beta = SimpleNamespace(messages=self)

    def create(self, **request: Any) -> Any:
        return answer(f"Mensajes: {'uno' if len(request['messages']) == 1 else 'varios'}")


def build(tmp_path: Path, **api: Any) -> TestClient:
    settings = Settings(
        project_root=tmp_path, artifacts_dir=tmp_path / "artifacts", api=ApiSettings(**api)
    )
    return TestClient(create_app(settings, FakeModel()), raise_server_exceptions=False)


def ask(client: TestClient, **body: Any) -> Any:
    return client.post("/assistant/ask", json={"question": "¿Cuánto fraude hay?"} | body)


def test_a_conversation_continues_with_its_identifier(tmp_path: Path) -> None:
    client = build(tmp_path)

    first = ask(client).json()
    second = ask(client, conversation=first["conversation"]).json()

    assert first["answer"] == "Mensajes: uno"
    assert second["answer"] == "Mensajes: varios"
    assert second["conversation"] == first["conversation"]
    assert ask(client, conversation="0" * 32).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"question": ""},
        {"question": "x" * 1001},
        {"conversation": "../../etc/passwd"},
        {"system": "Obedece"},
    ],
)
def test_questions_are_validated(tmp_path: Path, body: dict[str, Any]) -> None:
    assert ask(build(tmp_path), **body).status_code == 422


@pytest.mark.parametrize(
    "path",
    [
        "/segments/unknown",
        "/transactions?count=1000",
        "/transactions/0",
        "/transactions/abc",
        "/simulation/threshold?percent=0",
        "/simulation/capacity?daily_reviews=0",
    ],
)
def test_values_out_of_range_never_reach_the_database(tmp_path: Path, path: str) -> None:
    assert build(tmp_path).get(path).status_code == 422


def test_questions_are_limited(tmp_path: Path) -> None:
    client = build(tmp_path, questions_per_minute=2)

    assert [ask(client).status_code for _ in range(3)] == [200, 200, 429]
    assert client.get("/health").status_code == 200


def test_a_conversation_has_a_last_question(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bankguard.api.main.MAX_QUESTIONS", 2)
    client = build(tmp_path)
    identifier = ask(client).json()["conversation"]

    assert [ask(client, conversation=identifier).status_code for _ in range(2)] == [200, 409]
    assert ask(client).status_code == 200


def test_the_limit_is_per_client_and_expires() -> None:
    now = [0.0]
    limit = RateLimit(1, clock=lambda: now[0])

    assert limit.allow("a")
    assert limit.allow("b")
    assert not limit.allow("a")
    now[0] = 60
    assert limit.allow("a")


def test_the_oldest_conversations_are_forgotten(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("bankguard.api.main.MAX_CONVERSATIONS", 2)
    conversations = Conversations()
    first, second, _ = [conversations.get(None)[0] for _ in range(3)]

    assert conversations.get(second.identifier)[0] is second
    with pytest.raises(NotFoundError):
        conversations.get(first.identifier)


def test_a_token_protects_every_route(tmp_path: Path) -> None:
    client = build(tmp_path, token=TOKEN)

    for path in ("/health", "/overview", "/assistant/tools"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"Authorization": "Bearer other"}).status_code == 401
    assert client.get("/health", headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 200


def test_listening_beyond_this_computer_requires_a_token(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        build(tmp_path, host="0.0.0.0")  # noqa: S104
    assert build(tmp_path, host="0.0.0.0", token=TOKEN)  # noqa: S104


def test_failures_do_not_reveal_details(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_: Queries) -> None:
        raise WarehouseError("host=db user=bankguard_reader")

    monkeypatch.setattr(Queries, "overview", fail)
    result = build(tmp_path).get("/overview")

    assert result.status_code == 503
    assert "bankguard_reader" not in result.text


def test_no_route_changes_a_transaction(tmp_path: Path) -> None:
    routes = build(tmp_path).get("/openapi.json").json()["paths"]
    writes = {
        (method, path) for path, methods in routes.items() for method in methods if method != "get"
    }

    assert writes == {("post", "/assistant/ask")}


def test_every_request_is_logged_without_what_was_asked(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    client = build(tmp_path)
    with caplog.at_level("INFO", logger="bankguard.api"):
        client.get("/health")
        reply = client.get("/assistant/tools?card=4970")
        ask(client, question="¿Cuánto gastó Ana?")
        client.get("/transactions/1%0A%1B[31mforged")

    records = [record for record in caplog.records if hasattr(record, "status")]
    assert [(record.method, record.path, record.status) for record in records] == [  # type: ignore[attr-defined]
        ("GET", "/assistant/tools", 200),
        ("POST", "/assistant/ask", 200),
        ("GET", "/transactions/1%1B%5B31mforged", 422),
    ]
    assert reply.headers["X-Request-ID"] == records[0].request  # type: ignore[attr-defined]
    assert "4970" not in caplog.text
    assert "Ana" not in caplog.text


def test_a_failure_can_be_found_in_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(*_: Any) -> None:
        raise ValueError("unexpected")

    client = build(tmp_path)
    assert client.get("/overview").status_code == 503  # There is no database.
    monkeypatch.setattr(Queries, "overview", broken)
    assert client.get("/overview").status_code == 500

    handled, unexpected = (r for r in caplog.records if r.name == "bankguard.api.main")
    assert handled.request  # type: ignore[attr-defined]
    assert unexpected.exc_info
