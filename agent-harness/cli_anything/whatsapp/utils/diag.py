"""Optional diagnostic logging for cli-anything-whatsapp."""

import logging
import os
import sys

LOGGER_NAME = "cli_anything.whatsapp"


def is_debug() -> bool:
    return os.environ.get("CLI_ANYTHING_WHATSAPP_DEBUG", "").lower() in ("1", "true", "yes", "on")


def get_logger() -> logging.Logger:
    """Return the module logger.

    The handler/level is configured on the first call only; later calls reuse it
    (environment is evaluated once at first use).
    """
    logger = logging.getLogger(LOGGER_NAME)
    if not logger.handlers:
        if is_debug():
            h = logging.StreamHandler(sys.stderr)
            h.setFormatter(logging.Formatter("%(name)s %(levelname)s: %(message)s"))
            logger.addHandler(h)
            logger.setLevel(logging.DEBUG)
        else:
            logger.addHandler(logging.NullHandler())
            logger.setLevel(logging.WARNING)
    return logger
