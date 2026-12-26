"""The web interface with a fake API."""

import json
from typing import Any

import httpx2
import pytest
from streamlit.testing.v1 import AppTest

import bankguard.app.main as interface

SCRIPT = str(interface.__file__)
REPLY = {
    "conversation": "a" * 32,
    "answer": "El producto C. Importe: 391.421 $ y 100 $.",
    "outcome": "answered",
    "tools": [
        {"tool": "fraud_by_segment", "arguments": {}, "result": '{"a": 1}', "is_error": False}
    ],
    "unverified_figures": [],
    "model": "claude-test",
    "trace": "t",
}


class FakeApi:
    """Keeps the requests and gives the prepared answer."""

    def __init__(self, status: int = 200, **changes: Any) -> None:
        self.status = status
        self.body = REPLY | changes
        self.sent: list[dict[str, Any]] = []

    def __call__(self, method: str, url: str, **options: Any) -> httpx2.Response:
        self.sent.append({"method": method, "url": url, **options})
        return httpx2.Response(self.status, text=json.dumps(self.body))


def start(monkeypatch: pytest.MonkeyPatch, api: Any) -> AppTest:
    monkeypatch.setattr("httpx2.request", api)
    return AppTest.from_file(SCRIPT, default_timeout=60).run()


def test_a_conversation_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    api = FakeApi()
    app = start(monkeypatch, api)

    app.chat_input[0].set_value("¿Qué producto tiene más fraude?").run()
    app.chat_input[0].set_value("¿Y el segundo?").run()

    assert not app.exception
    first, second = [request["json"] for request in api.sent]
    assert first == {"question": "¿Qué producto tiene más fraude?", "conversation": None}
    assert second["conversation"] == REPLY["conversation"]
    assert len(app.chat_message) == 4
    # Two dollar signs would be shown as a formula.
    assert "391.421 \\$" in app.chat_message[1].markdown[0].value
    assert not app.warning


def test_figures_without_origin_are_shown_as_a_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    app = start(monkeypatch, FakeApi(unverified_figures=["25 %"]))

    app.chat_input[0].set_value("¿Cuánto fraude hay?").run()

    assert "25 %" in app.warning[0].value


@pytest.mark.parametrize(("status", "text"), [(503, "credenciales"), (429, "minuto")])
def test_failures_are_explained(monkeypatch: pytest.MonkeyPatch, status: int, text: str) -> None:
    app = start(monkeypatch, FakeApi(status))

    app.chat_input[0].set_value("¿Cuánto fraude hay?").run()

    assert not app.exception
    assert text in app.error[0].value


def test_the_api_may_be_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: Any, **__: Any) -> None:
        raise httpx2.ConnectError("refused")

    app = start(monkeypatch, refuse)
    app.chat_input[0].set_value("¿Cuánto fraude hay?").run()

    assert not app.exception
    assert "bankguard serve" in app.error[0].value


def test_the_reasons_keep_their_whole_names_and_their_order() -> None:
    reasons = [
        {"label": "Mismo dominio en los emails del comprador y del receptor", "contribution": -0.4},
        {"label": "Importe", "contribution": 0.2},
    ]

    chart = interface._reasons_chart(reasons)

    rows = chart["data"]["values"]
    assert [row["factor"] for row in rows] == [reason["label"] for reason in reasons]
    assert [row["effect"] for row in rows] == ["Baja el riesgo", "Sube el riesgo"]
    assert chart["encoding"]["y"]["sort"] is None
