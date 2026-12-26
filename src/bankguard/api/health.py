"""Check of a running API, for the container that hosts it. It needs nothing else installed."""

import os
import sys
import urllib.error
import urllib.request


def main() -> int:
    """Return 0 if the API of this computer answers, and 1 otherwise."""
    port = os.environ.get("BANKGUARD_API__PORT") or "8000"
    token = os.environ.get("BANKGUARD_API__TOKEN", "")
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/health", headers={"Authorization": f"Bearer {token}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=3) as response:  # noqa: S310
            return 0 if response.status == 200 else 1
    except (urllib.error.URLError, TimeoutError) as error:
        print(f"The API does not answer: {error}", file=sys.stderr)  # noqa: T201
        return 1


if __name__ == "__main__":
    sys.exit(main())
