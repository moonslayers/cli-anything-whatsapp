from typing import Any, Protocol, TypedDict


class PageFacade(Protocol):
    poll_timeout: float
    poll_interval: float
    sleeper: Any

    def evaluate(self, expr: str) -> Any: ...
    def click(self, selector: str) -> Any: ...
    def fill(self, selector: str, value: str) -> Any: ...
    def type_text(self, selector: str, value: str) -> Any: ...
    def keys(self, *keys: str) -> Any: ...
    def wait(self, seconds: float = 0.0) -> Any: ...


class RawChatRow(TypedDict, total=False):
    index: int
    name: str
    last_message: str
    unread: int
    _row: str
    _is_row: bool
    _archived: bool
    _has_title: bool


class RawMessage(TypedDict, total=False):
    pre: str
    metaText: str
    align: str
    tail: str
    rightAligned: bool
    idPrefix: str
    texts: list[str]
    emojis: list[str]
    hasMedia: bool
