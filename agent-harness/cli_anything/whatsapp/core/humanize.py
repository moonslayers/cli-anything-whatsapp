"""Humanized typing delays and helpers for WhatsApp Web page operations."""

import os
import random
import sys
import time
import unicodedata
from typing import Any, Callable, List, Optional

_FALSE_VALUES = {"0", "false", "no", "off"}

_VARIATION_SELECTORS = "\ufe00\ufe01\ufe02\ufe03\ufe04\ufe05\ufe06\ufe07\ufe08\ufe09\ufe0a\ufe0b\ufe0c\ufe0d\ufe0e\ufe0f"
_REGIONAL_INDICATOR_START = 0x1F1E6
_REGIONAL_INDICATOR_END = 0x1F1FF
_SKIN_TONE_START = 0x1F3FB
_SKIN_TONE_END = 0x1F3FF
_ZWJ = "\u200d"


def is_humanize_enabled(override: Optional[bool] = None) -> bool:
    if override is not None:
        return bool(override)
    raw = os.environ.get("CLI_ANYTHING_WHATSAPP_HUMANIZE")
    if raw is None:
        return True
    return str(raw).strip().lower() not in _FALSE_VALUES


def _rng(rng: Optional[Any]) -> Any:
    return rng if rng is not None else random


def _base_char_delay(rng: Any) -> float:
    return rng.uniform(0.025, 0.090)


def _micro_pause(rng: Any) -> float:
    if rng.random() < 0.05:
        return rng.uniform(0.120, 0.300)
    return 0.0


def _context_pause(ch: str, rng: Any) -> float:
    if ch == " ":
        return rng.uniform(0.030, 0.120)
    if ch in ".,;:!?":
        return rng.uniform(0.080, 0.220)
    return 0.0


def char_delay(ch: str, rng: Any) -> float:
    return _base_char_delay(rng) + _micro_pause(rng) + _context_pause(ch, rng)


def _is_combining(ch: str) -> bool:
    return unicodedata.combining(ch) > 0


def _is_regional_indicator(ch: str) -> bool:
    if not ch:
        return False
    cp = ord(ch)
    return _REGIONAL_INDICATOR_START <= cp <= _REGIONAL_INDICATOR_END


def segment_text(text: str) -> List[str]:
    """Segment text into typing units: grapheme clusters, newlines, tabs."""
    units: List[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\r":
            if i + 1 < n and text[i + 1] == "\n":
                i += 2
            else:
                i += 1
            units.append("\n")
            continue
        if ch == "\n":
            units.append("\n")
            i += 1
            continue
        # regional indicator pair (flag)
        if _is_regional_indicator(ch) and i + 1 < n and _is_regional_indicator(text[i + 1]):
            units.append(ch + text[i + 1])
            i += 2
            continue
        cluster = ch
        i += 1
        # combining marks
        while i < n and _is_combining(text[i]):
            cluster += text[i]
            i += 1
        # variation selectors
        while i < n and text[i] in _VARIATION_SELECTORS:
            cluster += text[i]
            i += 1
        # skin tone modifiers
        while i < n and _SKIN_TONE_START <= ord(text[i]) <= _SKIN_TONE_END:
            cluster += text[i]
            i += 1
        # ZWJ sequences
        while i < n and text[i] == _ZWJ:
            cluster += text[i]
            i += 1
            if i < n:
                cluster += text[i]
                i += 1
            while i < n and (_is_combining(text[i]) or text[i] in _VARIATION_SELECTORS or (_SKIN_TONE_START <= ord(text[i]) <= _SKIN_TONE_END)):
                cluster += text[i]
                i += 1
            # another regional pair after ZWJ handled by loop condition on next outer? break to outer while
        units.append(cluster)
    return units


def typing_delays(text: str, rng: Optional[Any] = None) -> List[float]:
    r = _rng(rng)
    if not text:
        return []
    units = segment_text(text)
    out = []
    for unit in units:
        key = "\n" if unit == "\n" else (unit[0] if unit else "")
        out.append(char_delay(key, r))
    return out


def final_enter_pause(rng: Optional[Any] = None) -> float:
    r = _rng(rng)
    return r.uniform(0.100, 0.400)


def _resolve_sleeper(page: Any, sleeper: Optional[Callable] = None) -> Callable:
    if sleeper is not None:
        return sleeper
    s = getattr(page, "sleeper", None)
    if callable(s):
        return s
    return time.sleep


def type_humanized(
    page: Any,
    text: str,
    *,
    selector: Optional[str] = None,
    rng: Optional[Any] = None,
    sleeper: Optional[Callable] = None,
) -> None:
    if not text:
        return
    r = _rng(rng)
    units = segment_text(text)
    delays = typing_delays(text, r)
    sl = _resolve_sleeper(page, sleeper)
    if selector is not None:
        page.click(selector)
    for unit, delay in zip(units, delays):
        sl(delay)
        if unit == "\n":
            page.keys("Shift+Enter")
        else:
            page.type_text(unit)


def enter_text(
    page: Any,
    text: str,
    *,
    selector: Optional[str] = None,
    rng: Optional[Any] = None,
    sleeper: Optional[Callable] = None,
    humanize: Optional[bool] = None,
) -> None:
    if not text:
        return
    if not is_humanize_enabled(humanize):
        # legacy instant path
        if selector is not None:
            try:
                page.fill(selector, text)
            except Exception:
                page.type_text(text)
        else:
            page.type_text(text)
        return
    try:
        type_humanized(page, text, selector=selector, rng=rng, sleeper=sleeper)
    except Exception as e:
        print(f"WARNING: humanized typing failed ({type(e).__name__}); falling back to instant insertion", file=sys.stderr)
        if selector is not None:
            try:
                page.fill(selector, "")
            except Exception:
                raise
            try:
                page.fill(selector, text)
            except Exception:
                raise
        else:
            page.type_text(text)
