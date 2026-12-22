"""Logging configuration shared by every entry point.

Modules obtain their logger with ``logging.getLogger(__name__)`` and never
configure handlers. Only entry points (CLI, API, app) call ``configure_logging``.
"""

import json
import logging
import logging.config
from datetime import UTC, datetime
from typing import Literal

# Attributes of every LogRecord; anything else was passed through ``extra``.
_STANDARD_ATTRIBUTES = frozenset(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    "taskName",
}


class JsonFormatter(logging.Formatter):
    """Format each record as one JSON object per line, with UTC timestamps."""

    def format(self, record: logging.LogRecord) -> str:
        """Serialise a record, including the fields passed through ``extra``."""
        payload: dict[str, object] = {
            key: value for key, value in vars(record).items() if key not in _STANDARD_ATTRIBUTES
        }
        # Written last so that ``extra`` cannot overwrite the core fields.
        payload |= {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


def configure_logging(level: str = "INFO", fmt: Literal["console", "json"] = "console") -> None:
    """Configure the root logger. Calling it again replaces the configuration.

    Args:
        level: Minimum level emitted by the ``bankguard`` loggers. Third-party
            libraries stay at WARNING to keep the output readable.
        fmt: ``console`` for people, ``json`` for log collectors.
    """
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "console": {"format": "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"},
                "json": {"()": JsonFormatter},
            },
            # stderr keeps stdout free for the actual output of the commands.
            "handlers": {"stderr": {"class": "logging.StreamHandler", "formatter": fmt}},
            "root": {"level": "WARNING", "handlers": ["stderr"]},
            "loggers": {"bankguard": {"level": level}},
        }
    )
