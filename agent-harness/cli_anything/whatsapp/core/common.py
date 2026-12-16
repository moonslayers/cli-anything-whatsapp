"""Shared primitives for core adapters (no browser transport)."""

import time

# Shared JS helper: clone a node and strip svg/icons/badges + icon-class tokens.
# Reused by chat_list and search JS snippets (keep behavior in sync).
CLEAN_NODE_JS = """const clean = (node) => {
  if (!node) return '';
  const clone = node.cloneNode(true);
  clone.querySelectorAll('svg, [data-icon], [data-testid="icon-unread-count"]').forEach(n => n.remove());
  return (clone.textContent || '')
    .replace(/(?:wds-)?ic-[a-z][a-z0-9-]{2,}/gi, ' ')
    .replace(/\\s+/g, ' ')
    .trim();
};"""


def data(res):
    return getattr(res, "data", res)


def _norm(s):
    return " ".join((s or "").split()).casefold()


def _titles_match(active, wanted):
    a, w = _norm(active), _norm(wanted)
    if not a or not w:
        return False
    if a == w:
        return True
    short, long = (w, a) if len(w) <= len(a) else (a, w)
    if len(short) < 4 or not long.startswith(short):
        return False
    rest = long[len(short) :]
    return not rest[:1].isalnum()


def poll_until(factory, predicate, timeout=10.0, interval=0.5, sleeper=time.sleep, error_factory=None):
    """Poll ``factory`` until ``predicate`` holds or ``timeout`` elapses.

    A factory exception propagates immediately and aborts polling. The final
    sleep is trimmed so polling never sleeps past the deadline.
    """
    deadline = time.monotonic() + max(0.0, timeout)
    last = None
    while True:
        last = factory()
        if predicate(last):
            return last
        now = time.monotonic()
        if now >= deadline:
            if error_factory is not None:
                raise error_factory(last, timeout)
            return last
        remaining = deadline - now
        sleeper(min(interval, remaining))
