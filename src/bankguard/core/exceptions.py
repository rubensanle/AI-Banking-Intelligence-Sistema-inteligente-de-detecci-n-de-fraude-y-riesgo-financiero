"""Exception hierarchy of the platform.

Expected failures derive from ``BankGuardError`` so that entry points can report
them cleanly, while genuine bugs keep their traceback.
"""


class BankGuardError(Exception):
    """Base class for every expected failure raised by the platform."""


class ConfigurationError(BankGuardError):
    """The configuration is missing, malformed or inconsistent."""


class DataError(BankGuardError):
    """A dataset is missing, unreadable or breaks its contract."""


class WarehouseError(BankGuardError):
    """PostgreSQL is unreachable, or a load or transformation failed."""


class NotFoundError(BankGuardError):
    """What was asked for does not exist, or the platform has no answer for it."""


class AssistantError(BankGuardError):
    """The language model is not configured, not available or did not answer."""
