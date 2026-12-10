"""Cursor opachi (base64url + JSON) per paginazione keyset condivisa."""

from __future__ import annotations

import base64
import json
from datetime import datetime
from typing import Any, Callable, TypeVar
from uuid import UUID

T = TypeVar("T")

DEFAULT_PAGE_SIZE = 15
MAX_PAGE_SIZE = 50
CATALOG_DEFAULT_PAGE_SIZE = 15
CATALOG_MAX_PAGE_SIZE = 20


def clamp_limit(
    limit: int | None,
    *,
    default: int = DEFAULT_PAGE_SIZE,
    maximum: int = MAX_PAGE_SIZE,
) -> int:
    """Restituisce un ``limit`` tra 1 e ``maximum``."""
    if limit is None:
        return default
    return max(1, min(limit, maximum))


def encode_cursor(payload: dict[str, Any]) -> str:
    """Serializza il payload del cursore in una stringa URL-safe."""
    raw = json.dumps(payload, default=_json_default).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> dict[str, Any]:
    """Decodifica un cursore prodotto da [encode_cursor]."""
    pad = "=" * (-len(cursor) % 4)
    raw = base64.urlsafe_b64decode(cursor + pad)
    return json.loads(raw.decode("utf-8"))


def paginate_slice(
    rows: list[T],
    *,
    limit: int | None,
    cursor: str | None,
    key: Callable[[T], tuple],
    descending: bool = False,
) -> tuple[list[T], str | None, bool]:
    """Applica keyset su una lista già ordinata. ``limit`` None restituisce tutto."""
    if limit is None:
        return rows, None, False
    visible = rows
    if cursor:
        anchor = decode_cursor(cursor)
        visible = _rows_after(visible, anchor, key, descending=descending)
    extra = len(visible) > limit
    page = visible[:limit]
    next_cursor = encode_cursor(_anchor_payload(page[-1], key)) if extra and page else None
    return page, next_cursor, extra


def _rows_after(
    rows: list[T],
    anchor: dict[str, Any],
    key: Callable[[T], tuple],
    *,
    descending: bool,
) -> list[T]:
    """Righe dopo il cursore, coerenti con l'ordinamento della lista sorgente."""
    anchor_tuple = _anchor_tuple(anchor)
    out: list[T] = []
    for row in rows:
        row_key = key(row)
        if descending:
            if row_key < anchor_tuple:
                out.append(row)
        elif row_key > anchor_tuple:
            out.append(row)
    return out


def _anchor_payload(row: Any, key: Callable[[Any], tuple]) -> dict[str, Any]:
    tup = key(row)
    payload: dict[str, Any] = {}
    for index, part in enumerate(tup):
        payload[f"k{index}"] = _cursor_scalar(part)
    return payload


def _anchor_tuple(anchor: dict[str, Any]) -> tuple:
    parts: list[Any] = []
    index = 0
    while f"k{index}" in anchor:
        parts.append(_restore_scalar(anchor[f"k{index}"]))
        index += 1
    return tuple(parts)


def _restore_scalar(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return UUID(value)
        except ValueError:
            pass
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return value
    return value


def _cursor_scalar(value: Any) -> Any:
    """JSON-safe anchor part (UUID/datetime from SQLAlchemy/asyncpg included)."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    uuid_hex = getattr(value, "hex", None)
    if isinstance(uuid_hex, str) and len(uuid_hex) == 32 and not isinstance(value, (str, bytes)):
        return str(value)
    return value


def _json_default(value: Any) -> str:
    normalized = _cursor_scalar(value)
    if isinstance(normalized, str):
        return normalized
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    raise TypeError(f"Unsupported cursor value type: {type(value)!r}")