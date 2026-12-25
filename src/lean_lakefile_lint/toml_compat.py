"""TOML loading compatibility layer for Python 3.9+ (tomllib on 3.11+, stdlib fallback on 3.9-3.10)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

try:
    import tomllib as _tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.9-3.10
    _tomllib = None  # type: ignore[assignment]


class TOMLDecodeError(ValueError):
    """Raised when TOML input cannot be parsed."""


_BARE_KEY_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_INT_RE = re.compile(r"^[+-]?(?:0|[1-9](?:_?[0-9])*)$")


def _strip_comment(line: str) -> str:
    """Strip a `# ...` comment outside single- or double-quoted strings."""
    in_double = False
    in_single = False
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if in_double:
            if ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
        elif in_single:
            if ch == "'":
                in_single = False
        else:
            if ch == '"':
                in_double = True
            elif ch == "'":
                in_single = True
            elif ch == "#":
                return line[:idx]
    return line


def _unescape_basic_string(raw: str) -> str:
    out: List[str] = []
    i = 0
    n = len(raw)
    escapes = {
        '"': '"',
        "\\": "\\",
        "b": "\b",
        "f": "\f",
        "n": "\n",
        "r": "\r",
        "t": "\t",
    }
    while i < n:
        ch = raw[i]
        if ch == "\\":
            if i + 1 >= n:
                raise TOMLDecodeError("Unterminated escape sequence in basic string")
            nxt = raw[i + 1]
            if nxt in escapes:
                out.append(escapes[nxt])
                i += 2
            elif nxt == "u" and i + 6 <= n:
                out.append(chr(int(raw[i + 2 : i + 6], 16)))
                i += 6
            elif nxt == "U" and i + 10 <= n:
                out.append(chr(int(raw[i + 2 : i + 10], 16)))
                i += 10
            else:
                raise TOMLDecodeError(f"Unsupported escape sequence: \\{nxt}")
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _parse_key_segment(text: str, pos: int) -> Tuple[str, int]:
    n = len(text)
    while pos < n and text[pos] in " \t":
        pos += 1
    if pos >= n:
        raise TOMLDecodeError("Expected key")
    ch = text[pos]
    if ch == '"':
        val, pos = _parse_basic_string(text, pos)
        return val, pos
    if ch == "'":
        val, pos = _parse_literal_string(text, pos)
        return val, pos
    start = pos
    while pos < n and (text[pos].isalnum() or text[pos] in "_-"):
        pos += 1
    seg = text[start:pos]
    if not seg or not _BARE_KEY_RE.match(seg):
        raise TOMLDecodeError(f"Invalid bare key near: {text[start:start + 16]!r}")
    return seg, pos


def _parse_dotted_key(text: str, pos: int = 0) -> Tuple[List[str], int]:
    parts: List[str] = []
    n = len(text)
    while True:
        seg, pos = _parse_key_segment(text, pos)
        parts.append(seg)
        while pos < n and text[pos] in " \t":
            pos += 1
        if pos < n and text[pos] == ".":
            pos += 1
            continue
        break
    return parts, pos


def _parse_basic_string(text: str, pos: int) -> Tuple[str, int]:
    n = len(text)
    if pos + 2 < n and text[pos : pos + 3] == '"""':
        pos += 3
        if pos < n and text[pos] == "\n":
            pos += 1
        end = text.find('"""', pos)
        if end == -1:
            raise TOMLDecodeError("Unterminated multiline basic string")
        return _unescape_basic_string(text[pos:end]), end + 3

    pos += 1  # skip opening '"'
    start = pos
    escaped = False
    while pos < n:
        ch = text[pos]
        if escaped:
            escaped = False
            pos += 1
            continue
        if ch == "\\":
            escaped = True
            pos += 1
            continue
        if ch == '"':
            return _unescape_basic_string(text[start:pos]), pos + 1
        if ch == "\n":
            raise TOMLDecodeError("Unescaped newline in basic string")
        pos += 1
    raise TOMLDecodeError("Unterminated basic string")


def _parse_literal_string(text: str, pos: int) -> Tuple[str, int]:
    n = len(text)
    if pos + 2 < n and text[pos : pos + 3] == "'''":
        pos += 3
        if pos < n and text[pos] == "\n":
            pos += 1
        end = text.find("'''", pos)
        if end == -1:
            raise TOMLDecodeError("Unterminated multiline literal string")
        return text[pos:end], end + 3

    pos += 1  # skip opening "'"
    start = pos
    while pos < n:
        ch = text[pos]
        if ch == "'":
            return text[start:pos], pos + 1
        if ch == "\n":
            raise TOMLDecodeError("Newline inside single-line literal string")
        pos += 1
    raise TOMLDecodeError("Unterminated literal string")


def _skip_ws_and_comments(text: str, pos: int) -> int:
    n = len(text)
    while pos < n:
        ch = text[pos]
        if ch in " \t\r\n":
            pos += 1
        elif ch == "#":
            nl = text.find("\n", pos)
            if nl == -1:
                return n
            pos = nl + 1
        else:
            break
    return pos


def _parse_inline_table(text: str, pos: int) -> Tuple[Dict[str, Any], int]:
    n = len(text)
    pos += 1  # skip '{'
    table: Dict[str, Any] = {}
    while True:
        pos = _skip_ws_and_comments(text, pos)
        if pos >= n:
            raise TOMLDecodeError("Unterminated inline table")
        if text[pos] == "}":
            return table, pos + 1
        key_parts, pos = _parse_dotted_key(text, pos)
        pos = _skip_ws_and_comments(text, pos)
        if pos >= n or text[pos] != "=":
            raise TOMLDecodeError("Expected '=' in inline table")
        pos += 1
        val, pos = _parse_value(text, pos)
        _set_nested(table, key_parts, val)
        pos = _skip_ws_and_comments(text, pos)
        if pos < n and text[pos] == ",":
            pos += 1
            continue
        if pos < n and text[pos] == "}":
            return table, pos + 1
        raise TOMLDecodeError("Expected ',' or '}' in inline table")


def _parse_array(text: str, pos: int) -> Tuple[List[Any], int]:
    n = len(text)
    pos += 1  # skip '['
    items: List[Any] = []
    while True:
        pos = _skip_ws_and_comments(text, pos)
        if pos >= n:
            raise TOMLDecodeError("Unterminated array")
        if text[pos] == "]":
            return items, pos + 1
        val, pos = _parse_value(text, pos)
        items.append(val)
        pos = _skip_ws_and_comments(text, pos)
        if pos < n and text[pos] == ",":
            pos += 1
            continue
        if pos < n and text[pos] == "]":
            return items, pos + 1
        raise TOMLDecodeError("Expected ',' or ']' in array")


def _parse_value(text: str, pos: int) -> Tuple[Any, int]:
    pos = _skip_ws_and_comments(text, pos)
    n = len(text)
    if pos >= n:
        raise TOMLDecodeError("Expected TOML value")

    ch = text[pos]
    if ch == '"':
        return _parse_basic_string(text, pos)
    if ch == "'":
        return _parse_literal_string(text, pos)
    if ch == "[":
        return _parse_array(text, pos)
    if ch == "{":
        return _parse_inline_table(text, pos)

    # Scalar token (boolean or integer)
    start = pos
    while pos < n and text[pos] not in " \t\r\n,#]}":
        pos += 1
    token = text[start:pos]
    if token == "true":
        return True, pos
    if token == "false":
        return False, pos
    if _INT_RE.match(token):
        return int(token.replace("_", "")), pos
    raise TOMLDecodeError(f"Unsupported or invalid TOML value: {token!r}")


def _set_nested(target: Dict[str, Any], key_parts: List[str], value: Any) -> None:
    cur = target
    for part in key_parts[:-1]:
        existing = cur.get(part)
        if existing is None:
            new_dict: Dict[str, Any] = {}
            cur[part] = new_dict
            cur = new_dict
        elif isinstance(existing, dict):
            cur = existing
        else:
            raise TOMLDecodeError(f"Cannot traverse non-table key {part!r}")
    leaf = key_parts[-1]
    if leaf in cur:
        raise TOMLDecodeError(f"Duplicate key {leaf!r}")
    cur[leaf] = value


def _get_or_create_table(root: Dict[str, Any], key_parts: List[str]) -> Dict[str, Any]:
    cur = root
    for part in key_parts:
        existing = cur.get(part)
        if existing is None:
            new_dict: Dict[str, Any] = {}
            cur[part] = new_dict
            cur = new_dict
        elif isinstance(existing, dict):
            cur = existing
        elif isinstance(existing, list) and existing and isinstance(existing[-1], dict):
            cur = existing[-1]
        else:
            raise TOMLDecodeError(f"Key {part!r} conflicts with existing non-table value")
    return cur


def _append_array_of_tables(root: Dict[str, Any], key_parts: List[str]) -> Dict[str, Any]:
    parent = _get_or_create_table(root, key_parts[:-1]) if len(key_parts) > 1 else root
    leaf = key_parts[-1]
    existing = parent.get(leaf)
    if existing is None:
        arr: List[Dict[str, Any]] = []
        parent[leaf] = arr
    elif isinstance(existing, list):
        arr = existing
    else:
        raise TOMLDecodeError(f"Key {leaf!r} is not an array of tables")
    new_entry: Dict[str, Any] = {}
    arr.append(new_entry)
    return new_entry


def load_fallback(text: str) -> Dict[str, Any]:
    """Parse a TOML subset (used on Python 3.9-3.10 and explicitly tested on all versions)."""
    root: Dict[str, Any] = {}
    current_table: Dict[str, Any] = root
    n = len(text)
    pos = 0

    while pos < n:
        pos = _skip_ws_and_comments(text, pos)
        if pos >= n:
            break

        # [[array_of_tables]]
        if text[pos : pos + 2] == "[[":
            pos += 2
            key_parts, pos = _parse_dotted_key(text, pos)
            while pos < n and text[pos] in " \t":
                pos += 1
            if text[pos : pos + 2] != "]]":
                raise TOMLDecodeError("Expected ']]' to close array-of-tables header")
            pos += 2
            line_end = text.find("\n", pos)
            tail = text[pos : n if line_end == -1 else line_end]
            if _strip_comment(tail).strip():
                raise TOMLDecodeError(f"Unexpected trailing tokens after header: {tail!r}")
            pos = n if line_end == -1 else line_end + 1
            current_table = _append_array_of_tables(root, key_parts)
            continue

        # [table]
        if text[pos] == "[":
            pos += 1
            key_parts, pos = _parse_dotted_key(text, pos)
            while pos < n and text[pos] in " \t":
                pos += 1
            if pos >= n or text[pos] != "]":
                raise TOMLDecodeError("Expected ']' to close table header")
            pos += 1
            line_end = text.find("\n", pos)
            tail = text[pos : n if line_end == -1 else line_end]
            if _strip_comment(tail).strip():
                raise TOMLDecodeError(f"Unexpected trailing tokens after header: {tail!r}")
            pos = n if line_end == -1 else line_end + 1
            current_table = _get_or_create_table(root, key_parts)
            continue

        # key = value
        key_parts, pos = _parse_dotted_key(text, pos)
        while pos < n and text[pos] in " \t":
            pos += 1
        if pos >= n or text[pos] != "=":
            raise TOMLDecodeError(f"Expected '=' after key {'.'.join(key_parts)!r}")
        pos += 1
        val, pos = _parse_value(text, pos)
        _set_nested(current_table, key_parts, val)

        # Ensure nothing unexpected remains on the same line
        line_end = text.find("\n", pos)
        tail = text[pos : n if line_end == -1 else line_end]
        if _strip_comment(tail).strip():
            raise TOMLDecodeError(f"Unexpected trailing tokens on assignment line: {tail!r}")
        pos = n if line_end == -1 else line_end + 1

    return root


def loads(text: str) -> Dict[str, Any]:
    """Parse a TOML string using stdlib ``tomllib`` on 3.11+ or ``load_fallback`` on 3.9-3.10."""
    if _tomllib is not None:
        try:
            return _tomllib.loads(text)
        except _tomllib.TOMLDecodeError as exc:
            raise TOMLDecodeError(str(exc)) from exc
    return load_fallback(text)
