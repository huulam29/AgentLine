"""Names, titles and search for runs (spec 013, phase 81).

A run's title is the name a person gave it, else a title-like field of its result, else its
input's title, ticket key or first line. The derived title and the text a search looks in are
stored in the ledger's `run_info` table, filled by `RunIndex` (a loop in `serve`): at most
`BATCH` runs per transaction, newest first, so an old database with thousands of runs opens at
once and becomes searchable from the newest run back. Reading a list never reads a result.

Everything stored is redacted first, and only then cut: a cut through the middle of a secret
would leave a part that redaction can't recognise.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from agentline.errors import ValidationError
from agentline.ledger.base import Execution, LedgerTx, Run, RunRow
from agentline.states import TERMINAL_RUN

log = logging.getLogger(__name__)

TITLE_MAX = 80  # an automatic title
NAME_MAX = 120  # a name a person typed
INPUT_CHARS = 2500  # of a run's search text
RESULT_CHARS = 3500
MAX_RESULT_BYTES = 256 * 1024  # a larger result is searched by its stored summary
MAX_WORDS = 8  # of one search
BATCH = 50
IDLE_S = 2.0
BUSY_S = 0.05
OVERLAP_S = 60.0  # how far back an idle pass looks (clocks of several workers)
MAX_ARCHIVE = 200  # runs per request
STATE = "run_index"  # App.runtime key

TITLE_KEYS = ("title", "subject", "headline", "name")
INPUT_TITLE_KEYS = ("title", "subject", "headline", "summary", "name")
TICKET_KEYS = ("issue_key", "ticket_key", "ticket", "issue", "key")
TEXT_KEYS = ("text", "topic", "question", "message", "request", "task", "description", "prompt")
NESTED_KEYS = ("fields", "issue", "ticket", "pull_request")
DELIVERIES = frozenset({"file.save", "email.send", "chat.send"})  # hand a result on, make none
SKIPPED_KEYS = frozenset({"feedback", "last_result"})  # Try again's are about the earlier run

_TICKET = re.compile(r"^[A-Z][A-Z0-9]+-\d+$")
_MARKUP = re.compile(r"^(#{1,6}\s+|[-*+>]\s+|\d+[.)]\s+)+")
_HEADING = re.compile(r"^#{1,3}\s+(\S.*)$", re.MULTILINE)
_SENTENCE = re.compile(r"^(.{12,}?[.!?])\s+\S")
_GREETING = re.compile(
    r"^(hi|hello|hey|dear|good (morning|afternoon|evening))\b[^,.!?:]{0,40}[,.!:]?$", re.IGNORECASE
)
_FILE_NAME = re.compile(r"^[^/\\]{1,120}\.[a-z][a-z0-9]{1,4}$", re.IGNORECASE)
_IDLIKE = re.compile(r"^[0-9a-f-]{16,}$|^https?://\S+$", re.IGNORECASE)


# -- text -----------------------------------------------------------------------------------------
def fold(text: str) -> str:
    """Text as it is compared: no case, no accents, single spaces."""
    plain = unicodedata.normalize("NFKD", text.replace("\x00", " "))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return " ".join(plain.casefold().replace("đ", "d").split())


def shorten(text: str, n: int = TITLE_MAX) -> str:
    """One line of at most `n` characters, cut between words."""
    text = " ".join(text.replace("\x00", " ").split())
    if len(text) <= n:
        return text
    cut = text[: n - 1]
    if (space := cut.rfind(" ")) > n // 2:
        cut = cut[:space]
    return cut.rstrip(" ,;:-") + "…"


def _clean(line: str) -> str:
    return _MARKUP.sub("", line.strip()).replace("**", "").replace("`", "").strip()


def first_line(text: str) -> str:
    """The first line that says something, not a greeting or the name of a file the text came
    from; only its first sentence when the line is long."""
    lines = [c for ln in text.splitlines() if (c := _clean(ln)) and any(map(str.isalnum, c))]
    says = (c for c in lines if not _GREETING.match(c) and not _FILE_NAME.match(c))
    line = next(says, lines[0] if lines else "")
    if len(line) > TITLE_MAX and (m := _SENTENCE.match(line)) and len(m[1]) <= TITLE_MAX:
        line = m[1].rstrip(".")
    return shorten(line)


def _named(value: dict[str, Any], keys: Iterable[str]) -> str:
    lower = {str(k).lower(): v for k, v in value.items()}
    for k in keys:
        v = lower.get(k)
        if isinstance(v, str) and len(v.strip()) >= 2 and not _IDLIKE.match(v.strip()):
            return first_line(v)
    return ""


def result_title(value: Any) -> str:
    """A result's own title: a title-like field, or the heading its text starts with."""
    if isinstance(value, dict):
        if title := _named(value, TITLE_KEYS):
            return title
        texts = [v for v in value.values() if isinstance(v, str)]
        return result_title(texts[0]) if len(texts) == 1 else ""
    if isinstance(value, str) and (m := _HEADING.match(value.lstrip())):
        return first_line(re.sub(r"\s#+$", "", m[1].rstrip()))
    return ""


def _ticket(payload: dict[str, Any]) -> str:
    for k in TICKET_KEYS:
        v = payload.get(k)
        if isinstance(v, dict):
            v = v.get("key")
        if isinstance(v, str) and _TICKET.match(v.strip()):
            return v.strip()
    return ""


def input_title(payload: Any) -> str:
    """What a run was started with, in a line: "PROJ-7 Fix the login page", "Team, travel is…"."""
    if isinstance(payload, str):
        return first_line(payload)
    if not isinstance(payload, dict):
        return ""
    own = {k: v for k, v in payload.items() if k not in SKIPPED_KEYS}
    ticket, title = _ticket(own), _named(own, INPUT_TITLE_KEYS)
    for k in NESTED_KEYS:
        v = own.get(k)
        if title or not isinstance(v, dict):
            continue
        inner = v.get("fields")
        title = _named(v, INPUT_TITLE_KEYS) or (
            _named(inner, INPUT_TITLE_KEYS) if isinstance(inner, dict) else ""
        )
    if ticket:
        return shorten(ticket if not title or ticket in title else f"{ticket} {title}")
    if title:
        return title
    strings = [own.get(k) for k in TEXT_KEYS] + list(own.values())
    for v in strings:
        if isinstance(v, str) and v.strip() and not _IDLIKE.match(v.strip()):
            return first_line(v)
    return ""


def flat_text(value: Any, limit: int) -> str:
    """The words in a JSON-like value (no keys), up to about `limit` characters."""
    out: list[str] = []
    room = limit
    stack = [value]
    while stack and room > 0:
        v = stack.pop()
        if isinstance(v, dict):
            stack.extend(reversed(list(v.values())))
        elif isinstance(v, (list, tuple)):
            stack.extend(reversed(v))
        elif isinstance(v, (str, int, float)) and not isinstance(v, bool):
            piece = str(v)[:room]
            out.append(piece)
            room -= len(piece) + 1
    return " ".join(out)


@dataclass(frozen=True)
class Query:
    words: tuple[str, ...] = ()
    number: int | None = None


def parse_query(q: str) -> Query:
    """ "travel #23": the words every match must have, and a run number."""
    number, words = None, []
    for w in fold(q[:500]).split():
        if m := re.fullmatch(r"#(\d{1,9})", w):
            number = int(m[1])
        else:
            words.append(w)
    return Query(tuple(dict.fromkeys(words))[:MAX_WORDS], number)


def title_of(row: RunRow, payload: Any = None, redactor: Any = None) -> str:
    """The title shown for a run, "" when it has none (the UI then uses "<pipeline> #<n>").
    `payload` is for a run that isn't filled in yet."""
    if row.title:
        return row.title
    if row.auto_title is not None:
        return row.auto_title
    if payload is None:
        return ""
    return input_title(redactor.redact_value(payload) if redactor is not None else payload)


# -- filling --------------------------------------------------------------------------------------
def _is_gate(x: Execution) -> bool:
    return x.detail.get("kind") == "gate" or (x.correlation_key or "").startswith("gate:")


def result_steps(app: Any, run: Run, execs: Sequence[Execution]) -> list[Execution]:
    """The steps whose outputs are the run's result, latest first: like the run view's Result
    (web/src/lib/result.ts), the last steps of the graph that wrote something, approval steps
    and steps that only save or send aside; else the step that finished last."""
    latest: dict[str, Execution] = {}
    for x in execs:
        if x.node_id not in latest or x.iteration >= latest[x.node_id].iteration:
            latest[x.node_id] = x
    gates = {n for n, x in latest.items() if _is_gate(x)}
    wrote = [x for n, x in latest.items() if n not in gates and x.status == "done" and x.result_ref]
    wrote.sort(key=lambda x: x.finished_at or 0, reverse=True)
    done = wrote
    with contextlib.suppress(Exception):  # a removed pipeline has no graph: use the last step
        graph = app.graph(run.flow, run)
        spec = graph.meta.get("spec")
        aside = gates | {n for n, s in (spec.nodes if spec else {}).items() if s.uses in DELIVERIES}
        done = [x for x in wrote if x.node_id not in aside] or wrote
        forward = [e for e in graph.edges if e.max_loops is None]
        # "summarize -> approve -> save" ends at summarize
        inner = {e.src for e in forward}
        for _ in aside:
            inner = {e.src for e in forward if e.dst in inner or e.dst not in aside}
        if ends := [x for x in done if x.node_id not in inner]:
            return ends
    return done[:1]


def _result(app: Any, tx: LedgerTx, digest: str) -> Any:
    store = app.scheduler.artifacts
    meta = store.meta(tx, digest)
    if meta is not None and meta.size > MAX_RESULT_BYTES:
        return {"summary": meta.summary}
    value = store.load(tx, digest)
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else value


def shown_result(app: Any, tx: LedgerTx, run: Run, x: Execution) -> Any:
    """What a step wrote, redacted, its fields in the order the step's schema has them (the
    store keeps them in alphabetical order)."""
    value = app.redactor.redact_value(_result(app, tx, x.result_ref or ""))
    schema = None
    with contextlib.suppress(Exception):  # the pipeline was removed
        schema = app.graph(run.flow, run).meta["spec"].nodes[x.node_id].output_schema
    return _in_order(value, schema)


def _in_order(value: Any, schema: Any) -> Any:
    if not isinstance(schema, dict):
        return value
    if isinstance(value, list):
        return [_in_order(v, schema.get("items")) for v in value]
    if not isinstance(value, dict):
        return value
    props = schema.get("properties")
    props = props if isinstance(props, dict) else {}
    keys = [*(k for k in props if k in value), *(k for k in value if k not in props)]
    return {k: _in_order(value[k], props.get(k)) for k in keys}


def _asked_order(app: Any, flow: str, payload: Any) -> Any:
    """The input with the answers that the form requires first: they say what the run is about
    (the ledger keeps the names in alphabetical order)."""
    if not isinstance(payload, dict):
        return payload
    with contextlib.suppress(Exception):  # the pipeline was removed, or has no form
        fields = app.graph(flow).meta["spec"].start.fields.values()
        names = [f.name for f in sorted(fields, key=lambda f: not f.required)]
        return {**{n: payload[n] for n in names if n in payload}, **payload}
    return payload


def derive(app: Any, tx: LedgerTx, run: Run) -> tuple[str, str]:
    """A run's automatic title and its search text, both redacted."""
    red = app.redactor
    payload = red.redact_value(run.payload)
    results = []
    for x in result_steps(app, run, tx.list_executions(run.id))[:3]:
        with contextlib.suppress(Exception):  # e.g. an artifact file someone deleted
            results.append(red.redact_value(_result(app, tx, x.result_ref or "")))
    title = next((t for v in results if (t := result_title(v))), "") or input_title(
        _asked_order(app, run.flow, payload)
    )
    parts = [
        run.flow,
        re.sub(r"[-_]+", " ", run.flow),
        run.id,
        title,
        flat_text(payload, INPUT_CHARS),
        flat_text(results, RESULT_CHARS),
    ]
    return title, fold(" ".join(parts))


class RunIndex:
    """Fills titles and search text a batch at a time; `step()` returns how many runs it did."""

    def __init__(self, app: Any) -> None:
        self.app = app
        self._since: float | None = None  # set once every older run is filled
        app.runtime.setdefault(STATE, {"catching_up": False})

    def step(self, limit: int = BATCH) -> int:
        started = time.time()
        with self.app.ledger.read() as tx:
            ids = tx.stale_run_ids(limit, self._since)
            found = [(run, *self._derive(tx, run)) for i in ids if (run := tx.get_run(i))]
        if found:
            with self.app.ledger.tx() as tx:
                for run, title, search in found:
                    tx.put_run_index(run.id, title, search, run.updated_at)
        if len(ids) < limit:
            self._since = started - OVERLAP_S
        self.app.runtime[STATE] = {"catching_up": self._since is None}
        return len(found)

    def _derive(self, tx: LedgerTx, run: Run) -> tuple[str, str]:
        try:
            return derive(self.app, tx, run)
        except Exception:  # one odd run must not stop the others, or be read again forever
            log.warning("run %s: no title or search text", run.id, exc_info=True)
            return "", fold(f"{run.flow} {run.id}")

    def catch_up(self, seconds: float = 3.0) -> bool:
        """Fill until nothing is left or the time is up (the CLI, with no `serve` running).
        True when every run is searchable."""
        end = time.monotonic() + seconds
        while self.step() == BATCH:
            if time.monotonic() > end:
                return False
        return True

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            wait = IDLE_S
            try:
                if await asyncio.to_thread(self.step) == BATCH:
                    wait = BUSY_S
            except Exception:
                log.exception("filling run titles failed; trying again")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), wait)


# -- what people change ---------------------------------------------------------------------------
_UNSET: Any = object()


def _cant_archive(row: RunRow) -> str | None:
    if row.status in TERMINAL_RUN:
        return None
    if row.status in ("waiting", "needs-review"):
        return "This run is waiting. Finish or cancel it before you archive it."
    return "This run is still going. Archive it when it has ended."


def _archive(app: Any, tx: LedgerTx, row: RunRow, on: bool, actor: str) -> None:
    if row.archived == on:
        return
    at = max(time.time(), row.updated_at) if on else None
    tx.set_run_info(row.id, archived_at=at)
    app._audit(tx, actor, "archive_run" if on else "unarchive_run", row.id, None, {})


def edit_run(
    app: Any,
    run_id: str,
    *,
    actor: str,
    title: Any = _UNSET,
    pinned: bool | None = None,
    archived: bool | None = None,
) -> RunRow:
    """Rename (`title`; "" or None goes back to the automatic one), pin or archive a run, all or
    nothing. Never touches the run itself: its state and `updated_at` stay."""
    with app.ledger.tx() as tx:
        row = tx.run_row(run_id)
        if row is None:
            raise ValidationError(f"no run {run_id}")
        if archived and (why := _cant_archive(row)):
            raise ValidationError(why)
        if title is not _UNSET:
            name = shorten(app.redactor.redact(str(title or "")), NAME_MAX) or None
            if name != row.title:
                tx.set_run_info(run_id, title=name, title_search=fold(name) if name else None)
                app._audit(tx, actor, "rename_run", run_id, None, {"title": name})
        if pinned is not None and pinned != (row.pinned_at is not None):
            tx.set_run_info(run_id, pinned_at=time.time() if pinned else None)
            app._audit(tx, actor, "pin_run" if pinned else "unpin_run", run_id, None, {})
        if archived is not None:
            _archive(app, tx, row, archived, actor)
        out = tx.run_row(run_id)
    assert out is not None
    return out


def archive_runs(app: Any, run_ids: Sequence[str], archived: bool, *, actor: str) -> dict[str, Any]:
    """Archive (or bring back) several runs: `{changed: [ids], skipped: [{id, reason}]}`."""
    if len(run_ids) > MAX_ARCHIVE:
        raise ValidationError(f"at most {MAX_ARCHIVE} runs at a time")
    changed, skipped = [], []
    with app.ledger.tx() as tx:
        for run_id in dict.fromkeys(run_ids):
            row = tx.run_row(run_id)
            why = (
                "There is no such run." if row is None else _cant_archive(row) if archived else None
            )
            if row is None or why:
                skipped.append({"id": run_id, "reason": why})
                continue
            _archive(app, tx, row, archived, actor)
            changed.append(run_id)
    return {"changed": changed, "skipped": skipped}


# -- the list -------------------------------------------------------------------------------------
def list_of(row: RunRow) -> dict[str, Any] | None:
    """The list (agentline.lists) that started the run, and its row there."""
    if row.list_id is None:
        return None
    return {"id": row.list_id, "title": row.list_title, "row": row.list_row}


def row_dict(app: Any, tx: LedgerTx, row: RunRow) -> dict[str, Any]:
    """A run as the lists show it (no payload)."""
    from agentline.scheduler import is_limit_wait

    payload = None
    if not row.title and row.auto_title is None and (run := tx.get_run(row.id)):
        payload = run.payload
    as_run = Run(row.id, row.flow, "", None, row.status, error=row.error)
    return {
        "id": row.id,
        "flow": row.flow,
        "number": row.number,
        "title": title_of(row, payload, app.redactor),
        "named": bool(row.title),
        "status": row.status,
        "error": row.error,
        "limit_wait": is_limit_wait(as_run),
        "terminal": row.status in TERMINAL_RUN,
        "cost_usd": row.cost_usd,
        "budget_usd": row.budget_usd,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "pinned": row.pinned_at is not None,
        "archived": row.archived,
        "list": list_of(row),
    }


def parse_cursor(cursor: str) -> tuple[float, str]:
    at, sep, run_id = cursor.partition("~")
    try:
        if sep and run_id:
            return float(at), run_id
    except ValueError:
        pass
    raise ValidationError("bad cursor")


def search(
    app: Any,
    q: str = "",
    *,
    statuses: Sequence[str] = (),
    flow: str | None = None,
    archived: bool = False,
    in_list: bool | None = None,
    cursor: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """One page of the run list: `runs` (newest first), `next_cursor`, and on the first page
    `pinned` (those runs aren't repeated in `runs`) and `pipelines` (the filter's choices)."""
    query = parse_query(q)
    common: dict[str, Any] = {
        "words": query.words,
        "number": query.number,
        "statuses": statuses,
        "flow": flow or None,
        "archived": archived,
        "in_list": in_list,
    }
    before = parse_cursor(cursor) if cursor else None
    apart = None if archived else False  # the archived list has no pinned group
    with app.ledger.read() as tx:
        rows = tx.search_runs(**common, pinned=apart, before=before, limit=limit + 1)
        more, rows = len(rows) > limit, rows[:limit]
        pins = [] if archived or before else tx.search_runs(**common, pinned=True, limit=100)
        out: dict[str, Any] = {
            "runs": [row_dict(app, tx, r) for r in rows],
            "pinned": [row_dict(app, tx, r) for r in pins],
            "next_cursor": f"{rows[-1].created_at!r}~{rows[-1].id}" if more else None,
        }
        if before is None:
            out["pipelines"] = tx.run_flows()
    out["catching_up"] = bool(app.runtime.get(STATE, {}).get("catching_up"))
    return out


def dumps_rows(rows: list[dict[str, Any]]) -> str:
    """Rows for a model or a terminal: short, one JSON object a line."""
    keys = ("id", "title", "flow", "number", "status", "created_at", "archived")
    return "\n".join(json.dumps({k: r[k] for k in keys}, ensure_ascii=False) for r in rows)
