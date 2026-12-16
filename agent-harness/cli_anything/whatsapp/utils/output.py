"""Shared human table + JSON output helpers."""

import sys


def json_envelope(ok=True, data=None, error=None):
    return {"ok": ok, "data": data, "error": error}


def _cell(value):
    """Single-line, column-safe rendering for a table cell."""
    if value is None:
        return ""
    return str(value).replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")


def print_table(headers, rows, *, file=None):
    out = file or sys.stdout
    headers = list(headers)
    cells = [[_cell(v) for v in row] for row in rows]
    widths = [len(str(h)) for h in headers]
    for row in cells:
        for i, v in enumerate(row[: len(widths)]):
            widths[i] = max(widths[i], len(v))
    sep = "  ".join("-" * w for w in widths)
    out.write("  ".join(str(h).ljust(w) for h, w in zip(headers, widths)) + "\n")
    out.write(sep + "\n")
    for row in cells:
        padded = row + [""] * (len(widths) - len(row))
        out.write("  ".join(v.ljust(w) for v, w in zip(padded, widths)) + "\n")
