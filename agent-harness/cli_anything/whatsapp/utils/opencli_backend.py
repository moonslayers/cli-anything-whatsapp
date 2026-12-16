"""OpenCLI subprocess execution layer for cli-anything-whatsapp."""

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional

from cli_anything.whatsapp.utils.errors import WhatsAppError


class OpenCLIError(WhatsAppError):
    """Raised when OpenCLI is missing or returns an error envelope."""

    def __init__(self, message: str, *, returncode: Optional[int] = None, stderr: str = "", stdout: str = ""):
        super().__init__(message)
        self.returncode = returncode
        self.stderr = stderr
        self.stdout = stdout


@dataclass
class Envelope:
    ok: bool
    data: Any = None
    error: Optional[str] = None
    raw: dict = field(default_factory=dict)


def _opencli_candidates() -> list:
    return [
        os.environ.get("OPENCLI_BIN"),
        "opencli",
        os.path.expanduser("~/.local/bin/opencli"),
        "/usr/local/bin/opencli",
        "/opt/homebrew/bin/opencli",
    ]


def resolve_opencli(explicit: Optional[str] = None) -> str:
    """Resolve opencli binary path. Raises OpenCLIError if missing."""
    candidates = [explicit] if explicit else []
    candidates += _opencli_candidates()
    for c in candidates:
        if not c:
            continue
        if os.path.isabs(c) and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
        found = shutil.which(c)
        if found:
            return found
    fnm_root = os.path.expanduser("~/.local/share/fnm")
    if os.path.isdir(fnm_root):
        max_depth = 6
        max_entries = 2000
        seen = 0
        for root, dirs, files in os.walk(fnm_root):
            rel = os.path.relpath(root, fnm_root)
            depth = 0 if rel == "." else rel.count(os.sep) + 1
            if depth > max_depth:
                dirs[:] = []
                continue
            if "opencli" in files:
                p = os.path.join(root, "opencli")
                if os.access(p, os.X_OK):
                    return p
            seen += len(files) + len(dirs)
            if seen > max_entries:
                break
    raise OpenCLIError("opencli binary not found. Install OpenCLI or set OPENCLI_BIN. Checked PATH and known fnm/npm global locations.")


class OpenCLIBackend:
    def __init__(self, binary: Optional[str] = None, timeout: float = 30.0, runner: Optional[Callable] = None):
        self.binary = binary
        self._resolved: Optional[str] = None
        self.timeout = timeout
        self.runner = runner or subprocess.run

    def _bin(self) -> str:
        if self._resolved is None:
            self._resolved = resolve_opencli(self.binary)
        return self._resolved

    def run(self, args: List[str], *, timeout: Optional[float] = None) -> Envelope:
        cmd = [self._bin()] + list(args)
        try:
            proc = self.runner(cmd, capture_output=True, text=True, timeout=timeout or self.timeout)
        except FileNotFoundError as e:
            raise OpenCLIError(f"opencli not found: {e}")
        except subprocess.TimeoutExpired as e:
            raise OpenCLIError(f"opencli timed out after {timeout or self.timeout}s", stderr=str(e))
        stdout = (proc.stdout or "").strip()
        stderr = (proc.stderr or "").strip()
        if not stdout:
            if proc.returncode != 0:
                raise OpenCLIError(
                    f"opencli failed (rc={proc.returncode}): {stderr}",
                    returncode=proc.returncode,
                    stderr=stderr,
                )
            raise OpenCLIError(
                "opencli returned empty stdout",
                returncode=proc.returncode,
                stderr=stderr,
            )
        if proc.returncode != 0:
            raise OpenCLIError(
                f"opencli failed (rc={proc.returncode}): {stderr or stdout}",
                returncode=proc.returncode,
                stderr=stderr,
                stdout=stdout,
            )
        try:
            raw = json.loads(stdout)
        except json.JSONDecodeError:
            raw = {"ok": proc.returncode == 0, "data": stdout, "error": stderr or None}
        if not isinstance(raw, dict):
            raw = {"ok": True, "data": raw}
        env = Envelope(
            ok=bool(raw.get("ok", proc.returncode == 0)),
            data=raw.get("data"),
            error=raw.get("error"),
            raw=raw,
        )
        if not env.ok:
            raise OpenCLIError(env.error or "opencli returned not ok", returncode=proc.returncode, stderr=stderr, stdout=stdout)
        return env

    def doctor(self) -> Envelope:
        return self.run(["doctor"])

    def browser_cmd(self, *args: str, session: Optional[str] = None) -> Envelope:
        cmd = ["browser"]
        if session:
            cmd += ["--session", session]
        cmd += list(args)
        return self.run(cmd)
