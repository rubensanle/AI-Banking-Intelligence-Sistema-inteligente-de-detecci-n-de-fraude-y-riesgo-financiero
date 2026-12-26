"""HTTP API: the predefined queries and the assistant. Every route reads; none decides.

Who can call it: by default only this computer. To listen beyond it, a token is required.
"""

import ipaddress
import logging
import secrets
import time
import uuid
from collections import OrderedDict, deque
from collections.abc import Awaitable, Callable
from threading import Lock
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from bankguard.assistant.agent import Assistant, Conversation
from bankguard.assistant.tools import TOOLS, Services
from bankguard.assistant.trace import TraceLog
from bankguard.core.config import Settings
from bankguard.core.exceptions import (
    AssistantError,
    BankGuardError,
    ConfigurationError,
    NotFoundError,
)
from bankguard.services.queries import Segment, Status

logger = logging.getLogger(__name__)

MAX_CONVERSATIONS = 200
MAX_QUESTIONS = 20
QUESTION_LENGTH = 1_000


class Question(BaseModel):
    """What a person asks. The conversation continues if its identifier is given."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=3, max_length=QUESTION_LENGTH)
    conversation: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


class UsedTool(BaseModel):
    """A tool that was used to answer, with what it returned."""

    tool: str
    arguments: dict[str, Any]
    result: str
    is_error: bool


class AssistantReply(BaseModel):
    """An answer and what supports it."""

    conversation: str
    answer: str
    outcome: str
    tools: list[UsedTool]
    unverified_figures: list[str] = Field(
        description="Figures that no tool returned. If there are any, do not trust them."
    )
    model: str
    trace: str


class Conversations:
    """Open conversations, in memory. The oldest ones are forgotten."""

    def __init__(self) -> None:
        """Start without conversations."""
        self._items: OrderedDict[str, tuple[Conversation, Lock]] = OrderedDict()
        self._lock = Lock()

    def get(self, identifier: str | None) -> tuple[Conversation, Lock]:
        """Return a conversation, or a new one if there is no identifier."""
        with self._lock:
            if identifier is None:
                item = Conversation(), Lock()
                self._items[item[0].identifier] = item
                while len(self._items) > MAX_CONVERSATIONS:
                    self._items.popitem(last=False)
                return item
            if identifier not in self._items:
                raise NotFoundError("The conversation has expired. Start another one")
            self._items.move_to_end(identifier)
            return self._items[identifier]


class RateLimit:
    """Questions of each client in the last minute: each one costs money."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic) -> None:
        """Set the limit. The clock can be replaced in tests."""
        self._limit = per_minute
        self._clock = clock
        self._calls: dict[str, deque[float]] = {}
        self._lock = Lock()

    def allow(self, client: str) -> bool:
        """Count a question, and say whether it is within the limit."""
        now = self._clock()
        with self._lock:
            for name in [name for name, calls in self._calls.items() if now - calls[-1] >= 60]:
                del self._calls[name]
            calls = self._calls.setdefault(client, deque())
            while calls and now - calls[0] >= 60:
                calls.popleft()
            if len(calls) >= self._limit:
                return False
            calls.append(now)
            return True


def _is_local(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _path(request: Request) -> str:
    """Return the path without control characters, which could forge an entry of the log."""
    return quote(request.url.path)


def _add_logging(app: FastAPI) -> None:
    """Log every request with an identifier, and answer the expected errors."""

    @app.middleware("http")
    async def log_request(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Neither the parameters nor the questions: they may hold data of a customer.
        identifier, start = uuid.uuid4().hex, time.perf_counter()
        request.state.identifier = identifier
        fields: dict[str, Any] = {
            "request": identifier,
            "method": request.method,
            "path": _path(request),
        }
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("%s %s failed", request.method, fields["path"], extra=fields)
            raise
        fields |= {
            "status": response.status_code,
            "milliseconds": round(1000 * (time.perf_counter() - start), 1),
        }
        # The container asks for its health every few seconds.
        routine = fields["path"] == "/health" and response.status_code == 200
        logger.log(
            logging.DEBUG if routine else logging.INFO,
            "%s %s %s",
            request.method,
            fields["path"],
            response.status_code,
            extra=fields,
        )
        response.headers["X-Request-ID"] = identifier
        return response

    @app.exception_handler(BankGuardError)
    def failed(request: Request, error: BankGuardError) -> JSONResponse:
        if isinstance(error, NotFoundError):
            return JSONResponse({"detail": str(error)}, 404)
        # The detail goes to the log: it may describe the database or the credentials.
        logger.error(
            "%s failed: %s", _path(request), error, extra={"request": request.state.identifier}
        )
        return JSONResponse({"detail": "The service is not available now"}, 503)


def _add_queries(app: FastAPI, services: Services) -> None:
    """Add the routes that read the warehouse and the model."""

    @app.get("/overview")
    def overview() -> dict[str, Any]:
        """Return the totals, the periods and the levels of risk."""
        return services.queries.overview()

    @app.get("/segments/{segment}")
    def segments(segment: Segment) -> dict[str, Any]:
        """Return the fraud rate of each category of a segment."""
        return services.queries.fraud_by_segment(segment)

    @app.get("/transactions")
    def transactions(
        count: Annotated[int, Query(ge=1, le=20)] = 10,
        day: Annotated[int | None, Query(ge=0, le=400)] = None,
        status: Status = "any",
    ) -> dict[str, Any]:
        """Return the transactions of the test period with most risk."""
        return services.queries.riskiest(count, day, status)

    @app.get("/transactions/{transaction_id}")
    def transaction(
        transaction_id: Annotated[int, Path(ge=1, le=2**31 - 1)],
    ) -> dict[str, Any]:
        """Return a transaction, its prediction and the reasons of the model."""
        return services.explain(transaction_id)

    @app.get("/model/performance")
    def performance() -> dict[str, Any]:
        """Return the quality of the model in each period and week."""
        return services.queries.performance()

    @app.get("/model/features")
    def features(count: Annotated[int, Query(ge=1, le=20)] = 10) -> dict[str, Any]:
        """Return the features that weigh most."""
        return services.queries.important_features(count)

    @app.get("/simulation/threshold")
    def threshold(percent: Annotated[float, Query(ge=0.1, le=99.9)]) -> dict[str, Any]:
        """Say what would have happened with another threshold. It changes nothing."""
        return services.queries.simulate(threshold_percent=percent)

    @app.get("/simulation/capacity")
    def capacity(daily_reviews: Annotated[int, Query(ge=1, le=3000)]) -> dict[str, Any]:
        """Say what would have happened with another number of reviews. It changes nothing."""
        return services.queries.simulate(daily_reviews=daily_reviews)


def _add_assistant(app: FastAPI, assistant: Assistant | None, limit: RateLimit) -> None:
    """Add the routes of the assistant. Without credentials it answers that it is not available."""
    conversations = Conversations()

    @app.get("/assistant/tools")
    def tools() -> list[dict[str, str]]:
        """Return everything that the assistant is allowed to do."""
        return [{"name": tool.name, "description": tool.description} for tool in TOOLS]

    @app.post("/assistant/ask")
    def ask(body: Question, request: Request) -> AssistantReply:
        """Answer a question with the authorised tools."""
        if assistant is None:
            raise HTTPException(503, "The assistant has no credentials for the Claude API")
        if not limit.allow(request.client.host if request.client else ""):
            raise HTTPException(429, "Too many questions. Wait a minute", {"Retry-After": "60"})
        conversation, busy = conversations.get(body.conversation)
        with busy:  # The questions of a conversation go one after another.
            asked = sum(
                message["role"] == "user" and isinstance(message["content"], str)
                for message in conversation.messages
            )
            if asked >= MAX_QUESTIONS:
                raise HTTPException(409, "The conversation is too long. Start another one")
            try:
                reply = assistant.ask(conversation, body.question)
            except AssistantError as error:
                logger.error("The assistant failed: %s", error)
                raise HTTPException(503, str(error)) from error
        return AssistantReply(
            conversation=conversation.identifier,
            answer=reply.text,
            outcome=reply.outcome,
            tools=[
                UsedTool(
                    tool=step.tool,
                    arguments=step.arguments,
                    result=step.result,
                    is_error=step.is_error,
                )
                for step in reply.steps
            ],
            unverified_figures=reply.unverified,
            model=reply.model,
            trace=reply.identifier,
        )


def create_app(settings: Settings, client: Any = None) -> FastAPI:  # noqa: ANN401
    """Build the API.

    Raises:
        ConfigurationError: If it would listen beyond this computer without a token.
    """
    if settings.api.token is None and not _is_local(settings.api.host):
        raise ConfigurationError(
            f"BANKGUARD_API__TOKEN is required to listen on {settings.api.host}"
        )
    services = Services(settings)
    trace = TraceLog(settings.artifacts_dir / "assistant" / "traces")
    try:
        assistant = Assistant(settings.assistant, services, trace, client)
    except AssistantError:
        assistant = None  # The rest of the API works without it.

    # Declared as a scheme so that the page of the documentation can ask for the token.
    bearer = HTTPBearer(auto_error=False)

    def authorised(
        given: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> None:
        if settings.api.token is None:
            return
        expected = settings.api.token.get_secret_value()
        received = given.credentials if given else ""
        if not secrets.compare_digest(received.encode(), expected.encode()):
            raise HTTPException(401, "Missing or wrong token", {"WWW-Authenticate": "Bearer"})

    app = FastAPI(
        title="BANKGUARD",
        summary="Demostración educativa con datos públicos. No toma decisiones sobre operaciones.",
        dependencies=[Depends(authorised)],
    )
    _add_logging(app)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Say that the API is running, without checking the database."""
        return {"status": "ok"}

    _add_queries(app, services)
    _add_assistant(app, assistant, RateLimit(settings.api.questions_per_minute))
    return app
