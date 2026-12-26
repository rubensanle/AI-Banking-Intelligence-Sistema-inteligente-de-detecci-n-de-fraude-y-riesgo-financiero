"""Creation of the local ``.env`` file with random passwords and tokens."""

import re
import secrets
from pathlib import Path

from bankguard.core.exceptions import ConfigurationError

_EMPTY_PASSWORD = re.compile(r"^(BANKGUARD_\w*(?:PASSWORD|TOKEN))=[^\S\n]*$", re.MULTILINE)
_ASSIGNED = re.compile(r"^(BANKGUARD_\w+)=[^\S\n]*\S", re.MULTILINE)


def create_env_file(project_root: Path) -> list[str]:
    """Create ``.env`` from its template, or add the passwords an existing one lacks.

    Values that already exist are never changed: the database would reject the new ones.

    Returns:
        The names of the passwords generated. Their values are only written to the file.

    Raises:
        ConfigurationError: If the template is missing.
    """
    template, target = project_root / ".env.example", project_root / ".env"
    if not template.is_file():
        raise ConfigurationError(f"Template not found: {template}")
    example = template.read_text(encoding="utf-8")
    current = target.read_text(encoding="utf-8") if target.is_file() else None

    if current is None:
        names = _EMPTY_PASSWORD.findall(example)
        content = _EMPTY_PASSWORD.sub(lambda match: f"{match[1]}={_password()}", example)
    else:
        assigned = set(_ASSIGNED.findall(current))
        names = [name for name in _EMPTY_PASSWORD.findall(example) if name not in assigned]
        kept = _EMPTY_PASSWORD.sub("", current).rstrip("\n") if names else current
        content = "\n".join([kept, *(f"{name}={_password()}" for name in names)]) + "\n"
    if names or current is None:
        target.write_text(content, encoding="utf-8", newline="\n")
    return names


def _password() -> str:
    return secrets.token_urlsafe(24)
