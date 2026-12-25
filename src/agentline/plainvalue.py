"""A step's output as text a person reads: a saved file, an email. The same layout as the web's
Copy (`web/src/lib/result.ts valueToText`): fields as headings, lists as bullets."""

from __future__ import annotations

import json
import re
from typing import Any

# outputs are stored with their fields in alphabetical order; these read best at the top
_FIRST = ("title", "headline", "subject", "name", "summary")
_ACRONYMS = {"ai", "api", "pr", "url", "id", "qa", "ci"}


def as_value(text: str) -> Any:
    """`{{step}}` in a template is a whole output as JSON: read it back; other text stays."""
    s = text.strip()
    if s[:1] in "{[" and s[-1:] in "}]":
        try:
            v = json.loads(s)
        except ValueError:
            return text
        if isinstance(v, (dict, list)):
            return v
    return text


def label(key: str) -> str:
    words = re.sub(r"[_-]+", " ", key).strip().split(" ")
    words = [w.upper() if w.lower() in _ACRONYMS else w for w in words]
    out = " ".join(words)
    return out[:1].upper() + out[1:]


def _ordered(v: dict[str, Any]) -> list[tuple[str, Any]]:
    rank = {k: i for i, k in enumerate(_FIRST)}
    return sorted(v.items(), key=lambda kv: rank.get(kv[0].lower(), len(rank)))


def in_order(value: Any, schema: Any) -> Any:
    """The fields in the order a step's `output_schema` has them (the store sorts them)."""
    if not isinstance(schema, dict):
        return value
    if isinstance(value, list):
        return [in_order(v, schema.get("items")) for v in value]
    if not isinstance(value, dict):
        return value
    props = schema.get("properties")
    props = props if isinstance(props, dict) else {}
    keys = [*(k for k in props if k in value), *(k for k in value if k not in props)]
    return {k: in_order(value[k], props.get(k)) for k in keys}


def to_text(v: Any, depth: int = 0) -> str:
    """Markdown."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, list):
        lines = []
        for x in v:
            if isinstance(x, dict):
                flat = "; ".join(f"{label(k)}: {_inline(y)}" for k, y in _ordered(x))
                lines.append(f"- {flat}")
            else:
                lines.append(f"- {_inline(x)}")
        return "\n".join(lines)
    if isinstance(v, dict):
        mark = "#" * min(depth + 2, 6)
        parts = [f"{mark} {label(k)}\n\n{to_text(x, depth + 1)}" for k, x in _ordered(v)]
        return "\n\n".join(p.rstrip() for p in parts)
    return str(v)


def _inline(v: Any) -> str:
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return " ".join(to_text(v).split("\n"))


def rows(v: Any) -> list[dict[str, Any]] | None:
    """The table in a value: a list of records, or the one such list among its fields."""
    if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
        return v
    if isinstance(v, dict):
        found = [r for x in v.values() if (r := rows(x) if isinstance(x, list) else None)]
        if len(found) == 1:
            return found[0]
    return None
