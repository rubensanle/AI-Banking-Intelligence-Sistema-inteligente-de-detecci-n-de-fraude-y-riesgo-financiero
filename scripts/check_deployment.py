"""Check that the deployed API and interface answer, are protected and share the same data.

Usage: ``uv run python scripts/check_deployment.py``. With ``--without-data`` it accepts an empty
warehouse, which is what continuous integration has: the datasets cannot be published.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from typing import Any

from bankguard.core.config import load_settings


def ask(url: str, token: str = "") -> tuple[int, Any]:
    """Return the status and the content of a page."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    request = urllib.request.Request(url, headers=headers)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
            status, content = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, content = error.code, error.read()
    except (urllib.error.URLError, OSError) as error:
        return 0, str(error)
    try:
        return status, json.loads(content)
    except ValueError:
        return status, content.decode(errors="replace")


def check(api: str, app: str, token: str, *, with_data: bool) -> list[tuple[str, bool]]:
    """Return every check with its result."""
    results = [
        ("the API rejects whoever has no token", ask(f"{api}/health")[0] == 401),
        ("the API answers", ask(f"{api}/health", token)[0] == 200),
        ("the interface answers", ask(f"{app}/_stcore/health")[0] == 200),
    ]
    status, _ = ask(f"{api}/overview", token)
    if not with_data:
        return [*results, ("without data, the API says that it is not available", status == 503)]
    results.append(("the API reads the warehouse", status == 200))
    status, found = ask(f"{api}/transactions?count=1", token)
    results.append(("the API lists the transactions", status == 200))
    if status == 200:
        number = found["transactions"][0]["transaction_id"]
        status, explained = ask(f"{api}/transactions/{number}", token)
        # It needs the model, its features and the published probability at the same time.
        results.append(("the model explains a transaction", status == 200 and bool(explained)))
    return results


def main(argv: list[str] | None = None) -> int:
    """Run the checks and return the process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-data", action="store_true", help="accept an empty warehouse")
    arguments = parser.parse_args(argv)
    settings = load_settings()
    token = settings.api.token.get_secret_value() if settings.api.token else ""
    results = check(
        f"http://127.0.0.1:{settings.api.port}",
        "http://127.0.0.1:8501",
        token,
        with_data=not arguments.without_data,
    )
    for name, passed in results:
        print(f"{'OK  ' if passed else 'FAIL'} {name}")
    return 0 if all(passed for _, passed in results) else 1


if __name__ == "__main__":
    sys.exit(main())
