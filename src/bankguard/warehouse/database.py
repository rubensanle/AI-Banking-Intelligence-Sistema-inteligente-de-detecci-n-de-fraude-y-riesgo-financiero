"""Connections to PostgreSQL."""

from typing import Literal

import psycopg

from bankguard.core.config import DatabaseSettings
from bankguard.core.exceptions import ConfigurationError, WarehouseError

Role = Literal["etl", "reader"]


def credentials(database: DatabaseSettings, role: Role) -> tuple[str, str]:
    """Return the user and password of a role.

    Raises:
        ConfigurationError: If the password is not configured.
    """
    if role == "etl":
        user, password = database.user, database.password
    else:
        user, password = database.reader_user, database.reader_password
    if password is None:
        raise ConfigurationError(f"No password for {user}. Run: bankguard init-env")
    return user, password.get_secret_value()


def connect(database: DatabaseSettings, role: Role) -> psycopg.Connection:
    """Open a connection. As a context manager it commits, or rolls back on error.

    Raises:
        WarehouseError: If the server does not answer or rejects the user.
    """
    user, password = credentials(database, role)
    try:
        return psycopg.connect(
            host=database.host,
            port=database.port,
            dbname=database.name,
            user=user,
            password=password,
            connect_timeout=5,
            application_name="bankguard",
        )
    except psycopg.OperationalError as exc:
        raise WarehouseError(
            f"Cannot connect to {database.name} at {database.host}:{database.port} as {user}. "
            f"Is it running? docker compose up -d --wait\n{exc}"
        ) from exc
