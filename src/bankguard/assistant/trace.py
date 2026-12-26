"""Record of what the assistant did, to be able to audit any answer."""

import json
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any


class TraceLog:
    """One JSON object per answer, in one file per day."""

    def __init__(self, directory: Path) -> None:
        """Keep the folder. It is created with the first record."""
        self._directory = directory
        self._lock = Lock()

    def write(self, record: dict[str, Any]) -> None:
        """Add a record with the current time."""
        now = datetime.now(UTC)
        line = json.dumps({"time": now.isoformat(timespec="seconds")} | record, ensure_ascii=False)
        with self._lock:
            self._directory.mkdir(parents=True, exist_ok=True)
            path = self._directory / f"{now:%Y-%m-%d}.jsonl"
            with path.open("a", encoding="utf-8", newline="\n") as file:
                file.write(line + "\n")
