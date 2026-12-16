"""Message extraction adapter for the open conversation."""

import re
from collections import Counter

from .common import data as _data
from .selectors import (
    ANY_TESTID,
    CONV_MSG_PREFIX,
    IMAGE_THUMB,
    LINK_PREVIEW,
    LINK_PREVIEW_TITLE,
    MESSAGE_IN_TAIL,
    MESSAGE_ITEM,
    MESSAGE_META,
    MESSAGE_OUT_TAIL,
    MESSAGE_PRE,
    MESSAGE_TEXT,
    QUOTED_MESSAGE,
    URL_ELEMENT,
)
from .types import PageFacade, RawMessage

# Raw bubble facts are collected in the page; direction/sender/timestamp/text
# are normalized in Python (unit-testable, language independent).
_EXTRACT_JS = (
    "(() => {\n"
    "  const bubbles = Array.from(document.querySelectorAll(" + repr(MESSAGE_ITEM) + "));\n"
    "  const main = document.querySelector('#main') || document.documentElement;\n"
    "  const mainRect = main.getBoundingClientRect();\n"
    "  return bubbles.map(b => {\n"
    "    const preEl = Array.from(b.querySelectorAll(" + repr(MESSAGE_PRE) + ")).find(x => !x.closest(" + repr(QUOTED_MESSAGE) + "));\n"
    "    const pre = preEl ? (preEl.getAttribute('data-pre-plain-text') || '') : '';\n"
    "    const meta = b.querySelector(" + repr(MESSAGE_META) + ");\n"
    "    const metaText = meta ? (meta.innerText || meta.textContent || '').trim() : '';\n"
    "    const parent = b.parentElement;\n"
    "    const align = parent ? (getComputedStyle(parent).alignItems || '') : '';\n"
    "    const tailEl = b.querySelector(" + repr(MESSAGE_OUT_TAIL) + ", " + repr(MESSAGE_IN_TAIL) + ");\n"
    "    const tail = tailEl ? (tailEl.dataset.testid === 'tail-out' ? 'out' : 'in') : null;\n"
    "    const conv = b.closest(" + repr(CONV_MSG_PREFIX) + ");\n"
    "    const id = conv ? (conv.getAttribute('data-id') || '') : '';\n"
    "    const rect = b.getBoundingClientRect();\n"
    "    const mid = mainRect.left + mainRect.width / 2;\n"
    "    const texts = [];\n"
    "    Array.from(b.querySelectorAll(" + repr(MESSAGE_TEXT) + "))\n"
    "      .filter(s => !s.querySelector(" + repr(MESSAGE_TEXT) + "))\n"
    "      .filter(s => !s.closest(" + repr(QUOTED_MESSAGE) + "))\n"
    "      .filter(s => !s.closest(" + repr(LINK_PREVIEW_TITLE) + ", " + repr(URL_ELEMENT) + "))\n"
    "      .forEach(s => {\n"
    "        const t = (s.innerText || s.textContent || '').trim();\n"
    "        if (t && texts.indexOf(t) === -1) texts.push(t);\n"
    "      });\n"
    "    const emojis = [];\n"
    "    Array.from(b.querySelectorAll('img[alt]')).forEach(im => {\n"
    "      const alt = im.getAttribute('alt') || '';\n"
    "      const w = im.getBoundingClientRect ? im.getBoundingClientRect().width : 0;\n"
    "      if (alt && alt.length <= 16 && w <= 48 && !im.closest(" + repr(LINK_PREVIEW) + ", " + repr(IMAGE_THUMB) + ")) emojis.push(alt);\n"
    "    });\n"
    "    const mediaTestids = Array.from(b.querySelectorAll(" + repr(ANY_TESTID) + "))\n"
    "      .filter(x => !x.closest(" + repr(QUOTED_MESSAGE) + "))\n"
    "      .map(x => x.dataset.testid || '')\n"
    "      .filter(t => /image|video|audio|sticker|document|ptt|gif|media|file|pdf/i.test(t));\n"
    "    const hasMedia = mediaTestids.length > 0 || Array.from(b.querySelectorAll('img, video, audio'))\n"
    "      .some(x => !x.closest(" + repr(QUOTED_MESSAGE) + "));\n"
    "    return {\n"
    "      pre,\n"
    "      metaText,\n"
    "      align,\n"
    "      tail,\n"
    "      idPrefix: id.slice(0, 4),\n"
    "      rightAligned: (rect.left + rect.width / 2) >= mid,\n"
    "      texts,\n"
    "      emojis: emojis.slice(0, 12),\n"
    "      hasMedia,\n"
    "    };\n"
    "  });\n"
    "})()"
)

_PRE_RE = re.compile(r"^\[(?P<stamp>[^\]]*)\]\s*(?P<sender>.*?):\s*$")
_TIME_RE = re.compile(r"\d{1,2}:\d{2}")


def parse_pre_plain_text(pre):
    """Parse WhatsApp's ``[11:19, 12/15/2026] Sender: `` metadata."""
    m = _PRE_RE.match(pre or "")
    if not m:
        return None, None
    stamp = (m.group("stamp") or "").strip()
    sender = (m.group("sender") or "").strip()
    sender = re.sub(r"[\u200e\u200f\u202a-\u202e]", "", sender).strip() or None
    timestamp = stamp.split(",")[0].strip() or stamp
    return sender, timestamp


def _meta_time(meta_text):
    m = _TIME_RE.search(meta_text or "")
    return m.group(0) if m else None


def _direction(raw: RawMessage):
    align = (raw.get("align") or "").lower()
    if "end" in align:
        return "out"
    if "start" in align:
        return "in"
    tail = raw.get("tail")
    if tail in ("in", "out"):
        return tail
    if raw.get("rightAligned"):
        return "out"
    if (raw.get("idPrefix") or "") == "3EB0":
        return "out"
    return "in"


def _message_text(raw: RawMessage):
    texts = [t for t in (raw.get("texts") or []) if t]
    if texts:
        return "\n".join(texts)
    emojis = [e for e in (raw.get("emojis") or []) if e]
    if emojis:
        return "".join(emojis)
    if raw.get("hasMedia"):
        return "[media]"
    return "[system]"


def normalize_messages(raws: list[RawMessage], chat_name=None):
    """Turn raw bubble facts into ``direction/sender/timestamp/text`` rows."""
    parsed = []
    for raw in raws or []:
        if not isinstance(raw, dict):
            continue
        sender, timestamp = parse_pre_plain_text(raw.get("pre"))
        parsed.append(
            {
                "direction": _direction(raw),
                "sender": sender,
                "timestamp": timestamp or _meta_time(raw.get("metaText")) or "",
                "text": _message_text(raw),
            }
        )

    own = Counter(m["sender"] for m in parsed if m["direction"] == "out" and m["sender"])
    own_name = own.most_common(1)[0][0] if own else None
    incoming = {m["sender"] for m in parsed if m["direction"] == "in" and m["sender"]}
    one_to_one = bool(chat_name and incoming) and all(" ".join(s.split()).casefold() == " ".join(chat_name.split()).casefold() for s in incoming)
    for m in parsed:
        if m["sender"]:
            continue
        if m["direction"] == "out" and own_name:
            m["sender"] = own_name
        elif m["direction"] == "in" and one_to_one:
            m["sender"] = chat_name
    return parsed


def read_messages(backend: PageFacade, limit=20, chat_name=None):
    raw = _data(backend.evaluate(_EXTRACT_JS)) or []
    msgs = normalize_messages(raw, chat_name=chat_name)
    if limit is not None:
        if limit <= 0:
            msgs = []
        else:
            msgs = msgs[-limit:]
    return list(msgs)
