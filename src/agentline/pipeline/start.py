"""A pipeline's start point: which node takes a run's input, and how.

    start:
      node: intake          # default: the graph's start node
      input: json | text    # default json; a `type: chat` start node is always chat
      template: { task: "" }  # json: what the Start run popup is pre-filled with
      fields:                 # json: the Start a run form, in this order (phase 83)
        notes: { label: Your notes, help: Paste them as they are., kind: long, required: true }
        tone: { label: Tone, kind: choice, choices: [Friendly, Formal], default: Friendly }

- json: the payload is the JSON you give; with no `template`, the template lists the payload
  fields the pipeline's templates read (`{{payload.task}}` -> `{"task": ""}`).
  `fields` describes the form instead: kind text (default) / long / choice / number / yes-no /
  list, a label, help, `required`, a `default` and an `example` ("Fill in the example"). A start
  that leaves a field out (Chat, a chat app, a schedule) gets its default or an empty value, so
  the prompts never miss one. With text input, `fields: { text: {...} }` describes the one box.
- text: the payload is `{"text": "..."}`; an agent start node whose prompt doesn't read
  `{{payload.text}}` gets it appended as an `## Input` section.
- chat: the payload is `{"text": <first message>}` and the start node is a gatekeeper you
  talk to (agentline.runchat).
"""

from __future__ import annotations

from typing import Any

from agentline.pipeline.spec import PipelineSpec

TEXT_SECTION = "\n\n## Input\n{text}\n"


def start_node(spec: PipelineSpec) -> str | None:
    """`start.node`, else the first node without an incoming (non-loop) edge."""
    if spec.start.node:
        return spec.start.node
    from agentline.pipeline.validate import skeleton

    starts = skeleton(spec).start_nodes()
    return starts[0] if starts else None


def input_kind(spec: PipelineSpec) -> str:
    node = spec.nodes.get(start_node(spec) or "")
    if node is not None and node.type == "chat":
        return "chat"
    return spec.start.input or "json"


def payload_fields(spec: PipelineSpec) -> list[str]:
    from agentline.dryrun import referenced_paths
    from agentline.tryagain import FEEDBACK_FIELD

    paths = referenced_paths(spec).get("payload", set())
    read = sorted(p for p in paths if p.split(".")[0] != FEEDBACK_FIELD)  # set by Try again
    return [*spec.start.fields, *(p for p in read if p.split(".")[0] not in spec.start.fields)]


def form(spec: PipelineSpec) -> list[dict[str, Any]]:
    """`start.fields` for the Start a run form, only the keys that are set."""
    out = []
    for f in spec.start.fields.values():
        d: dict[str, Any] = {"name": f.name, "kind": f.kind, "required": f.required}
        for k in ("label", "help", "default", "example"):
            if (v := getattr(f, k)) is not None:
                d[k] = v
        if f.choices:
            d["choices"] = list(f.choices)
        out.append(d)
    return out


def form_words(spec: PipelineSpec) -> str:
    """The form in one line for the Chat: `notes (required), tone (one of: Friendly, Formal)`."""
    parts = []
    for f in spec.start.fields.values():
        facts = ["required"] if f.required else []
        if f.choices:
            facts.append(f"one of: {', '.join(f.choices)}")
        elif f.kind not in ("text", "long"):
            facts.append(f.kind)
        parts.append(f.name + (f" ({'; '.join(facts)})" if facts else ""))
    return ", ".join(parts)


def complete_payload(spec: PipelineSpec, payload: Any) -> Any:
    """The payload with every declared form field present: what wasn't given gets the field's
    default (else an empty value). Words given to a form pipeline (`/run <pipeline> <words>`
    makes `{"text": ...}`) answer its first long, else first text, question."""
    fields = spec.start.fields
    if not fields or not isinstance(payload, dict) or input_kind(spec) != "json":
        return payload
    out = dict(payload)
    if set(out) == {"text"} and "text" not in fields:
        texts = [f.name for f in fields.values() if f.kind in ("text", "long")]
        longs = [n for n in texts if fields[n].kind == "long"]
        if texts:
            out[(longs or texts)[0]] = out.pop("text")
    for f in fields.values():
        if out.get(f.name) is None:
            out[f.name] = f.blank
    return out


def default_template(spec: PipelineSpec) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for path in payload_fields(spec):
        cur = out
        *heads, last = path.split(".")
        for h in heads:
            nxt = cur.get(h)
            if not isinstance(nxt, dict):
                nxt = cur[h] = {}
            cur = nxt
        cur.setdefault(last, "")
    out.update({f.name: f.blank for f in spec.start.fields.values()})
    return out


def start_info(spec: PipelineSpec) -> dict[str, Any]:
    """What the Start run popup (and `/run` in chat apps) needs to know."""
    kind = input_kind(spec)
    template = None
    if kind == "json":
        template = (
            spec.start.template if spec.start.template is not None else default_template(spec)
        )
        if spec.start.template is not None and spec.start.fields:
            template = {**{f.name: f.blank for f in spec.start.fields.values()}, **template}
    out = {
        "node": start_node(spec),
        "input": kind,
        "template": template,
        "fields": payload_fields(spec),
    }
    if spec.start.fields and kind != "chat":
        out["form"] = form(spec)
    return out


def payload_for(spec: PipelineSpec, *, text: str | None = None, payload: Any = None) -> Any:
    """The run's payload from what the user gave: text for text/chat pipelines, JSON else.
    Text given to a json pipeline is kept as {"text": ...} too (a chat app can only send text)."""
    if text is not None:
        return {"text": text}
    return {} if payload is None else payload
