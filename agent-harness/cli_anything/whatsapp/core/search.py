"""Search adapter using WhatsApp's real search UI.

Global search types into the sidebar search input; scoped search opens the
in-chat search drawer of the verified conversation. WhatsApp performs the
matching and rendering -- this module never substring-filters a local copy of
the chat list. Results are parsed from the rendered result rows, then the
search UI is cleared/closed again.
"""

import time

from ..utils.diag import get_logger
from ..utils.errors import PreconditionError
from .chat_list import active_chat_title, detect_state
from .common import CLEAN_NODE_JS, _titles_match, poll_until
from .common import data as _data
from .humanize import enter_text, is_humanize_enabled
from .selectors import (
    CHAT_FRAME_PRIMARY_DETAIL,
    CONVERSATION_HEADER_SEARCH,
    GLOBAL_SEARCH_CHAT_LIST,
    GLOBAL_SEARCH_INPUT,
    GLOBAL_SEARCH_MESSAGE_ROW,
    GLOBAL_SEARCH_NO_RESULTS,
    IN_CHAT_SEARCH_BUTTON_LABELS,
    IN_CHAT_SEARCH_DRAWER,
    IN_CHAT_SEARCH_INPUT,
    IN_CHAT_SEARCH_MESSAGE_LIST,
    IN_CHAT_SEARCH_NO_RESULTS,
    LAST_MESSAGE,
    LAST_MSG_STATUS,
    MESSAGE_YOURSELF_ROW,
    SEARCH_RESULT,
    TEXT_HIGHLIGHT,
)
from .selectors import CHAT_SECONDARY as CHAT_FRAME_SECONDARY
from .selectors import CHAT_TIMESTAMP as CHAT_LIST_TIMESTAMP
from .selectors import CHAT_TITLE as CHAT_FRAME_TITLE
from .types import PageFacade

# JS markers keep the probes recognizable to fake backends in unit tests.
_GLOBAL_SEARCH_JS = (
    """(() => {
  // cli-search-global-snapshot
  const text = (el) => el ? ((el.innerText || el.textContent || '').trim()) : '';
  CLEAN_NODE_JS_PLACEHOLDER
  const titleOf = (el) => {
    if (!el) return '';
    const t = el.querySelector('span[title]');
    return ((t && t.getAttribute('title')) || text(el)).trim();
  };
  const strip = (s) => (s || '').replace(/[\\u200e\\u200f\\u202a-\\u202e\\u2066-\\u2069]/g, '').trim();  # noqa: E501
  const pane = document.querySelector('#pane-side');
  const input = document.querySelector('"""
    + GLOBAL_SEARCH_INPUT
    + """');  # noqa: E501
  const root = pane ? pane.querySelector('"""
    + GLOBAL_SEARCH_CHAT_LIST
    + """') : null;
  const rows = [];
  let highlights = 0;
  if (root) {
    highlights = root.querySelectorAll('"""
    + TEXT_HIGHLIGHT
    + """').length;
    Array.from(root.querySelectorAll('[role="row"]')).forEach((r) => {
      const msg = r.querySelector('"""
    + GLOBAL_SEARCH_MESSAGE_ROW
    + """');
      const frame = r.querySelector('"""
    + SEARCH_RESULT
    + """');
      const selfRow = r.querySelector('"""
    + MESSAGE_YOURSELF_ROW
    + """');
      if (msg) {
        const status = msg.querySelector('"""
    + LAST_MSG_STATUS
    + """');
        rows.push({
          kind: 'message',
          chat: titleOf(msg.querySelector('"""
    + CHAT_FRAME_TITLE
    + """')),
          timestamp: text(msg.querySelector('"""
    + CHAT_FRAME_PRIMARY_DETAIL
    + """')),
          snippet: strip((status && (status.getAttribute('title') || text(status))) || text(msg.querySelector('"""
    + CHAT_FRAME_SECONDARY
    + """')))  # noqa: E501
        });
      } else if (frame) {
        const hasTime = !!(r.querySelector('"""
    + CHAT_LIST_TIMESTAMP
    + """') || frame.querySelector('"""
    + CHAT_LIST_TIMESTAMP
    + """'));  # noqa: E501
        rows.push({
          kind: hasTime ? 'chat' : 'contact',
          chat: titleOf(frame.querySelector('"""
    + CHAT_FRAME_TITLE
    + """')),
          snippet: clean(frame.querySelector('"""
    + CHAT_FRAME_SECONDARY
    + """')) || clean(frame.querySelector('"""
    + LAST_MESSAGE
    + """'))  # noqa: E501
        });
      } else if (selfRow) {
        rows.push({
          kind: 'chat',
          chat: titleOf(selfRow.querySelector('"""
    + CHAT_FRAME_TITLE
    + """')),
          snippet: clean(selfRow.querySelector('"""
    + CHAT_FRAME_SECONDARY
    + """'))
        });
      } else {
        rows.push({kind: 'header'});
      }
    });
  }
  return {
    has_input: !!input,
    query: input ? (input.value || '') : '',
    no_results: !!(pane && pane.querySelector('"""
    + GLOBAL_SEARCH_NO_RESULTS
    + """')),  # noqa: E501
    highlights: highlights,
    rows
  };
})()"""
)
_GLOBAL_SEARCH_JS = _GLOBAL_SEARCH_JS.replace("CLEAN_NODE_JS_PLACEHOLDER", CLEAN_NODE_JS)

_DRAWER_PROBE_JS = (
    """(() => {
  // cli-search-drawer-probe
  const drawer = document.querySelector('"""
    + IN_CHAT_SEARCH_DRAWER
    + """');
  const input = drawer ? drawer.querySelector('input[role="textbox"]') : null;
  const list = drawer ? drawer.querySelector('"""
    + IN_CHAT_SEARCH_MESSAGE_LIST
    + """') : null;
  return {
    drawer: !!drawer,
    input: !!input,
    query: input ? (input.value || '') : '',
    message_list: !!list,
    result_count: list ? list.querySelectorAll('[role="listitem"]').length : 0,
    no_results: !!(drawer && drawer.querySelector('"""
    + IN_CHAT_SEARCH_NO_RESULTS
    + """'))
  };
})()"""
)

_IN_CHAT_SEARCH_JS = (
    """(() => {
  // cli-search-in-chat-snapshot
  const drawer = document.querySelector('"""
    + IN_CHAT_SEARCH_DRAWER
    + """');
  if (!drawer) return {drawer: false, input: false, query: '', results: [], no_results: false};
  const text = (el) => el ? ((el.innerText || el.textContent || '').trim()) : '';
  const strip = (s) => (s || '').replace(/[\\u200e\\u200f\\u202a-\\u202e\\u2066-\\u2069]/g, '').trim();  # noqa: E501
  const input = drawer.querySelector('input[role="textbox"]');
  const list = drawer.querySelector('"""
    + IN_CHAT_SEARCH_MESSAGE_LIST
    + """');
  const results = [];
  if (list) {
    Array.from(list.querySelectorAll('[role="listitem"]')).forEach((it) => {
      const status = it.querySelector('"""
    + LAST_MSG_STATUS
    + """');
      results.push({
        sender: text(it.querySelector('"""
    + CHAT_FRAME_TITLE
    + """')),
        timestamp: text(it.querySelector('"""
    + CHAT_FRAME_PRIMARY_DETAIL
    + """')),
        snippet: strip((status && (status.getAttribute('title') || text(status))) || text(it.querySelector('"""
    + CHAT_FRAME_SECONDARY
    + """')))  # noqa: E501
      });
    });
  }
  return {
    drawer: true,
    input: !!input,
    query: input ? (input.value || '') : '',
    results,
    no_results: !!drawer.querySelector('"""
    + IN_CHAT_SEARCH_NO_RESULTS
    + """')
  };
})()"""
)


def _as_dict(value):
    return value if isinstance(value, dict) else {}


def _timeout(backend: PageFacade, timeout):
    if timeout is not None:
        return timeout
    v = getattr(backend, "poll_timeout", None)
    return v if isinstance(v, (int, float)) else 10.0


def _interval(backend: PageFacade, interval):
    if interval is not None:
        return interval
    v = getattr(backend, "poll_interval", None)
    return v if isinstance(v, (int, float)) else 0.5


def normalize_query(query):
    """Validate and normalize a search query (whitespace/newlines -> spaces)."""
    if not isinstance(query, str):
        raise PreconditionError("Search query must be text.")
    normalized = " ".join(query.split())
    if not normalized:
        raise PreconditionError("Search query must not be empty.")
    return normalized


def _css_attr(tag, attr, value):
    escaped = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'{tag}[{attr}="{escaped}"]'


def _global_input_selector():
    return GLOBAL_SEARCH_INPUT


def _in_chat_button_selectors():
    selectors = ["#main header " + CONVERSATION_HEADER_SEARCH]
    selectors += [_css_attr("#main header button", "aria-label", label) for label in IN_CHAT_SEARCH_BUTTON_LABELS]
    return selectors


def _probe_global(backend: PageFacade):
    return _as_dict(_data(backend.evaluate(_GLOBAL_SEARCH_JS)))


def _probe_drawer(backend: PageFacade):
    return _as_dict(_data(backend.evaluate(_DRAWER_PROBE_JS)))


def _probe_in_chat(backend: PageFacade):
    return _as_dict(_data(backend.evaluate(_IN_CHAT_SEARCH_JS)))


def _row_fingerprint(rows, keys):
    return tuple(tuple(r.get(k) for k in keys) for r in rows)


def _names_fingerprint(rows):
    return tuple((r.get("kind"), r.get("chat"), r.get("snippet")) for r in rows if isinstance(r, dict) and r.get("kind") != "header")


def _wait_global_results(backend: PageFacade, query, baseline, timeout, interval, sleeper):
    last_fp = {"value": None}

    def factory():
        snap = _probe_global(backend)
        rows = [r for r in (snap.get("rows") or []) if isinstance(r, dict)]
        kinds = {r.get("kind") for r in rows}
        applied = bool(snap.get("no_results")) or "message" in kinds or bool(snap.get("highlights")) or _names_fingerprint(rows) != baseline
        ready = snap.get("query") == query and applied and (bool(snap.get("no_results")) or bool(kinds & {"header", "message"}))
        fp = (
            snap.get("query"),
            bool(snap.get("no_results")),
            _row_fingerprint(rows[:60], ("kind", "chat", "snippet")),
        )
        if ready and fp == last_fp["value"]:
            return snap
        last_fp["value"] = fp if ready else None
        # stash snap for error reporting
        factory.last_snap = snap
        factory.last_rows = rows
        return None

    def error_factory(last, t):
        snap = getattr(factory, "last_snap", {}) or {}
        rows = getattr(factory, "last_rows", []) or []
        typed = snap.get("query") == query
        raise PreconditionError(
            f"Global search results did not appear within {t:.1f}s "
            f"(query entered={typed}, rendered rows={len(rows)}). "
            "WhatsApp may still be loading or its search may be stuck; "
            "retry, or reload the WhatsApp Web tab."
        )

    result = poll_until(factory, lambda r: r is not None, timeout=timeout, interval=interval, sleeper=sleeper, error_factory=error_factory)
    return result


def _wait_in_chat_results(backend: PageFacade, query, timeout, interval, sleeper):
    last_fp = {"value": None}

    def factory():
        snap = _probe_in_chat(backend)
        results = [r for r in (snap.get("results") or []) if isinstance(r, dict)]
        ready = snap.get("query") == query and (bool(snap.get("no_results")) or bool(results))
        fp = (
            snap.get("query"),
            bool(snap.get("no_results")),
            _row_fingerprint(results[:60], ("snippet", "timestamp", "sender")),
        )
        if ready and fp == last_fp["value"]:
            return snap
        last_fp["value"] = fp if ready else None
        factory.last_snap = snap
        factory.last_results = results
        return None

    def error_factory(last, t):
        snap = getattr(factory, "last_snap", {}) or {}
        results = getattr(factory, "last_results", []) or []
        typed = snap.get("query") == query
        raise PreconditionError(f"In-chat search results did not appear within {t:.1f}s (query entered={typed}, rendered results={len(results)}). WhatsApp may still be loading; retry.")

    return poll_until(factory, lambda r: r is not None, timeout=timeout, interval=interval, sleeper=sleeper, error_factory=error_factory)


def _public_global_items(snap):
    items = []
    for row in snap.get("rows") or []:
        if not isinstance(row, dict):
            continue
        kind = row.get("kind")
        name = (row.get("chat") or "").strip()
        if kind not in ("chat", "message", "contact") or not name:
            continue
        item = {"chat": name, "snippet": row.get("snippet") or "", "type": kind}
        if kind == "message" and (row.get("timestamp") or "").strip():
            item["timestamp"] = row["timestamp"].strip()
        items.append(item)
    return items


def _public_in_chat_items(snap, chat_name):
    items = []
    for row in snap.get("results") or []:
        if not isinstance(row, dict):
            continue
        item = {"chat": chat_name, "snippet": row.get("snippet") or "", "type": "message"}
        if (row.get("timestamp") or "").strip():
            item["timestamp"] = row["timestamp"].strip()
        if (row.get("sender") or "").strip():
            item["sender"] = row["sender"].strip()
        items.append(item)
    return items


def _clear_global_search(backend: PageFacade, selector):
    """Clear the sidebar search so the normal chat list returns."""
    errors = []
    try:
        backend.fill(selector, "")
    except Exception as e:  # fall through to Escape-based cleanup
        get_logger().debug("swallowed exception: %s", type(e).__name__)
        errors.append(str(e))
    probe = _probe_global(backend)
    if not probe.get("has_input") or (probe.get("query") or "") == "":
        return
    try:
        backend.click(selector)
        backend.keys("Escape")
    except Exception as e:
        get_logger().debug("swallowed exception: %s", type(e).__name__)
        errors.append(str(e))
    probe = _probe_global(backend)
    if (probe.get("query") or "") != "":
        detail = f" ({'; '.join(errors)})" if errors else ""
        raise PreconditionError("Could not clear the WhatsApp search input; the sidebar may still be filtered. Press Escape in the WhatsApp search box and retry." + detail)


def search_global(backend: PageFacade, query, keep=False, timeout=None, interval=None, sleeper=time.sleep, humanize=None):
    """Search all chats/contacts/messages through WhatsApp's sidebar search."""
    query = normalize_query(query)
    detect_state(backend)
    selector = _global_input_selector()
    pre = _probe_global(backend)
    if pre.get("query"):
        # Start from a clean sidebar so the baseline is the unfiltered list.
        try:
            backend.fill(selector, "")
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            pass
        pre = _probe_global(backend)
    baseline = _names_fingerprint(pre.get("rows") or [])
    try:
        if is_humanize_enabled(humanize):
            enter_text(backend, query, selector=selector, sleeper=sleeper, humanize=True)
        else:
            backend.fill(selector, query)
    except Exception as e:
        get_logger().debug("swallowed exception: %s", type(e).__name__)
        raise PreconditionError(f"Could not enter text in the WhatsApp sidebar search input ({selector}): {e}. Make sure WhatsApp Web is open and the sidebar is visible, then retry.") from e
    try:
        snap = _wait_global_results(
            backend,
            query,
            baseline,
            _timeout(backend, timeout),
            _interval(backend, interval),
            sleeper,
        )
    except Exception as e:
        get_logger().debug("swallowed exception: %s", type(e).__name__)
        clear_error = None
        try:
            _clear_global_search(backend, selector)
        except Exception as ce:
            get_logger().debug("swallowed exception: %s", type(ce).__name__)
            clear_error = ce
        if clear_error is not None:
            raise PreconditionError(f"{e} Additionally, cleanup failed: {clear_error}") from e
        raise
    if not keep:
        _clear_global_search(backend, selector)
    return _public_global_items(snap)


def _open_in_chat_search(backend: PageFacade, timeout, interval, sleeper):
    if _probe_drawer(backend).get("input"):
        return
    last_error = None
    clicked = None
    for selector in _in_chat_button_selectors():
        try:
            backend.click(selector)
            clicked = selector
            break
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            last_error = e
    if clicked is None:
        raise PreconditionError(
            "Could not find the in-chat search button in the conversation header. "
            "Open a chat first; if the UI language is unsupported, click the search "
            f"icon manually and retry. Last error: {last_error}"
        )

    def error_factory(last, t):
        raise PreconditionError(f"In-chat search did not open within {t:.1f}s after clicking {clicked}. WhatsApp may still be loading; retry.")

    poll_until(lambda: _probe_drawer(backend), lambda p: bool(p.get("input")), timeout=timeout, interval=interval, sleeper=sleeper, error_factory=error_factory)


def _close_in_chat_search(backend: PageFacade, timeout, interval, sleeper):
    """Clear the in-chat search query and close the drawer."""
    if not _probe_drawer(backend).get("input"):
        return
    try:
        backend.fill(IN_CHAT_SEARCH_INPUT, "")
    except Exception as e:
        get_logger().debug("swallowed exception: %s", type(e).__name__)
        pass
    try:
        backend.keys("Escape")
    except Exception as e:
        get_logger().debug("swallowed exception: %s", type(e).__name__)
        pass
    poll_until(lambda: _probe_drawer(backend), lambda p: not bool(p.get("input")), timeout=timeout, interval=interval, sleeper=sleeper)
    # Escape did not close it: try the drawer's close button.
    for label in ("Close", "Cerrar"):
        try:
            backend.click(_css_attr(IN_CHAT_SEARCH_DRAWER + " button", "aria-label", label))
            break
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            continue

    def error_factory(last, t):
        raise PreconditionError("Could not close the in-chat search drawer; press Escape in WhatsApp to restore the conversation before retrying.")

    poll_until(lambda: _probe_drawer(backend), lambda p: not bool(p.get("input")), timeout=timeout, interval=interval, sleeper=sleeper, error_factory=error_factory)


def search_in_chat(backend: PageFacade, query, chat_name=None, keep=False, timeout=None, interval=None, sleeper=time.sleep, humanize=None):
    """Search inside the open conversation through WhatsApp's in-chat search."""
    query = normalize_query(query)
    detect_state(backend)
    active = (active_chat_title(backend) or "").strip()
    name = (chat_name or active or "").strip()
    if not name:
        raise PreconditionError("Could not determine the open chat; open a chat first or pass its name.")
    if chat_name and active and not _titles_match(active, chat_name):
        raise PreconditionError(f"The open conversation '{active}' does not match the requested chat '{chat_name}'; refusing to return mislabeled results.")
    timeout = _timeout(backend, timeout)
    interval = _interval(backend, interval)
    try:
        _open_in_chat_search(backend, timeout, interval, sleeper)
    except Exception as e:
        get_logger().debug("swallowed exception: %s", type(e).__name__)
        # A late-rendered drawer must not be left open on failure.
        try:
            _close_in_chat_search(backend, timeout, interval, sleeper)
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            pass
        raise
    try:
        if is_humanize_enabled(humanize):
            enter_text(backend, query, selector=IN_CHAT_SEARCH_INPUT, sleeper=sleeper, humanize=True)
        else:
            backend.fill(IN_CHAT_SEARCH_INPUT, query)
        snap = _wait_in_chat_results(backend, query, timeout, interval, sleeper)
    except Exception as e:
        get_logger().debug("swallowed exception: %s", type(e).__name__)
        close_error = None
        try:
            _close_in_chat_search(backend, timeout, interval, sleeper)
        except Exception as ce:
            get_logger().debug("swallowed exception: %s", type(ce).__name__)
            close_error = ce
        if close_error is not None:
            raise PreconditionError(f"{e} Additionally, cleanup failed: {close_error}") from e
        raise
    if not keep:
        _close_in_chat_search(backend, timeout, interval, sleeper)
    return _public_in_chat_items(snap, name)


def clear_search(backend: PageFacade, timeout=None, interval=None, sleeper=time.sleep):
    """Clear sidebar search input and close in-chat search drawer (idempotent)."""
    detect_state(backend)
    timeout = _timeout(backend, timeout)
    interval = _interval(backend, interval)
    selector = _global_input_selector()
    errors = []
    try:
        _clear_global_search(backend, selector)
    except Exception as e:
        get_logger().debug("swallowed exception: %s", type(e).__name__)
        errors.append(str(e))
    try:
        if _probe_drawer(backend).get("input"):
            _close_in_chat_search(backend, timeout, interval, sleeper)
    except Exception as e:
        get_logger().debug("swallowed exception: %s", type(e).__name__)
        errors.append(str(e))
    probe = _probe_global(backend)
    drawer = _probe_drawer(backend)
    if (probe.get("query") or "") != "" or drawer.get("input"):
        detail = f" ({'; '.join(errors)})" if errors else ""
        raise PreconditionError("Could not clear WhatsApp search UI; sidebar input or drawer still open." + detail)
    return {
        "cleared": True,
        "global_query": probe.get("query") or "",
        "drawer_open": bool(drawer.get("input")),
    }
