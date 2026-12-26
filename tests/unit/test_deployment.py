"""Rules of the containers and of continuous integration that are easy to break without noticing."""

import http.server
import json
import re
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

from bankguard.api import health
from check_deployment import check

TOKEN = "a-token-only-for-tests"  # noqa: S105


@pytest.fixture
def services(repository_root: Path) -> dict[str, Any]:
    compose = yaml.safe_load((repository_root / "docker-compose.yml").read_text("utf-8"))
    result: dict[str, Any] = compose["services"]
    return result


def test_nothing_is_published_beyond_this_computer(services: dict[str, Any]) -> None:
    ports = [port for service in services.values() for port in service["ports"]]

    assert len(ports) == 3
    assert [port for port in ports if not port.startswith("127.0.0.1:")] == []


def test_each_container_only_knows_the_passwords_it_uses(services: dict[str, Any]) -> None:
    api, app = (json.dumps(services[name]["environment"]) for name in ("api", "app"))

    assert "READER_PASSWORD" in api
    assert "ADMIN_PASSWORD" not in api
    assert "DATABASE__PASSWORD" not in api
    assert "DATABASE" not in app
    assert "ASSISTANT" not in app


def test_the_containers_cannot_change_the_model_or_the_data(services: dict[str, Any]) -> None:
    mounts = [volume for volume in services["api"]["volumes"] if volume.startswith("./")]

    assert len(mounts) == 2
    assert [volume for volume in mounts if not volume.endswith(":ro")] == []
    for name in ("api", "app"):
        assert services[name]["read_only"] is True
        assert services[name]["cap_drop"] == ["ALL"]
        assert services[name]["profiles"] == ["app"]


def test_the_images_are_pinned_and_do_not_run_as_root(repository_root: Path) -> None:
    text = (repository_root / "docker/serving/Dockerfile").read_text("utf-8")
    external = re.findall(r"^(?:FROM|COPY --from=)\s*(\S*:\S+)", text, re.MULTILINE)

    assert len(external) == 2
    assert [image for image in external if "@sha256:" not in image] == []
    stages = re.split(r"^FROM ", text, flags=re.MULTILINE)
    for name in ("api", "app"):
        (stage,) = (part for part in stages if part.split("\n")[0].endswith(f"runtime AS {name}"))
        assert "\nUSER bankguard\n" in stage
        assert "\nHEALTHCHECK " in stage


def test_only_the_source_enters_the_images(repository_root: Path) -> None:
    lines = (repository_root / ".dockerignore").read_text("utf-8").splitlines()
    rules = [line for line in lines if line and not line.startswith("#")]

    assert rules[0] == "*"
    allowed = {rule[1:] for rule in rules if rule.startswith("!")}
    assert allowed == {"pyproject.toml", "uv.lock", "README.md", "configs", "src"}


def test_continuous_integration_is_pinned_and_can_only_read(repository_root: Path) -> None:
    text = (repository_root / ".github/workflows/ci.yml").read_text("utf-8")
    workflow = yaml.safe_load(text)
    used = re.findall(r"uses: (\S+)", text)

    assert used
    assert [action for action in used if not re.search(r"@[0-9a-f]{40}$", action)] == []
    assert workflow["permissions"] == {"contents": "read"}
    assert "secrets." not in text


def test_the_versions_of_uv_agree(repository_root: Path) -> None:
    dockerfile = (repository_root / "docker/serving/Dockerfile").read_text("utf-8")
    workflow = (repository_root / ".github/workflows/ci.yml").read_text("utf-8")

    assert re.findall(r"astral-sh/uv:([\d.]+)", dockerfile) == re.findall(
        r"UV_VERSION: ([\d.]+)", workflow
    )


class Handler(http.server.BaseHTTPRequestHandler):
    """An API and an interface that behave well."""

    with_data = True

    def do_GET(self) -> None:
        protected = self.path != "/_stcore/health"
        if protected and self.headers.get("Authorization") != f"Bearer {TOKEN}":
            return self.reply(401)
        if self.path == "/health" or not protected:
            return self.reply(200)
        if not self.with_data:
            return self.reply(503)
        return self.reply(200, {"transactions": [{"transaction_id": 1}]})

    def reply(self, status: int, content: Any = None) -> None:
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(content).encode())

    def log_message(self, *arguments: Any) -> None:
        """Keep the output of the tests clean."""


@pytest.fixture
def server() -> Iterator[int]:
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as running:
        thread = threading.Thread(target=running.serve_forever)
        thread.start()
        yield running.server_address[1]
        running.shutdown()
        thread.join()


def test_the_check_of_a_deployment_finds_what_fails(
    server: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"http://127.0.0.1:{server}"

    results = check(url, url, TOKEN, with_data=True)
    assert len(results) == 6
    assert all(passed for _, passed in results)
    assert not all(passed for _, passed in check(url, url, TOKEN, with_data=False))
    assert not all(passed for _, passed in check(url, url, "other", with_data=True))
    monkeypatch.setattr(Handler, "with_data", False)
    assert all(passed for _, passed in check(url, url, TOKEN, with_data=False))
    assert not all(passed for _, passed in check(url, url, TOKEN, with_data=True))


def test_the_container_knows_whether_its_api_answers(
    server: int, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("BANKGUARD_API__PORT", str(server))
    monkeypatch.setenv("BANKGUARD_API__TOKEN", TOKEN)
    assert health.main() == 0

    monkeypatch.setenv("BANKGUARD_API__TOKEN", "other")
    assert health.main() == 1
    assert "other" not in capsys.readouterr().err
