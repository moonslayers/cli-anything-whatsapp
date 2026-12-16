"""Typed application errors with actionable messages and exit-code mapping."""


class WhatsAppError(Exception):
    exit_code = 1


class PreconditionError(WhatsAppError):
    """Missing Brave/OpenCLI/bridge, WhatsApp UI not ready/login required."""

    exit_code = 2


class ActionRefusedError(WhatsAppError):
    """Action refused (e.g., safety guard)."""

    exit_code = 3


EXIT_CODES = {
    PreconditionError: 2,
    ActionRefusedError: 3,
    WhatsAppError: 1,
}


def exit_code_for(exc):
    for cls in type(exc).__mro__:
        if cls in EXIT_CODES:
            return EXIT_CODES[cls]
    return 1
