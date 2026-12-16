"""Shared helpers for e2e/CLI tests. _resolve_cli returns CLI entrypoint invocation list."""

import os
import shutil


def _resolve_cli():
    # Prefer installed console script if available; fall back to python -m.
    if shutil.which("cli-anything-whatsapp"):
        return ["cli-anything-whatsapp"]
    return ["python", "-m", "cli_anything.whatsapp"]


E2E_ENV = "CLI_ANYTHING_WHATSAPP_E2E"


def e2e_enabled():
    return os.environ.get(E2E_ENV, "").strip() in ("1", "true", "yes")
