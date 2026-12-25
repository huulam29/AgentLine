// The editor's Steps tab (spec 017): the pipeline as a numbered list in plain words, with "add a
// step here" between steps. The inspector beside it is the same one the graph uses.
import { Fragment, useEffect, useRef, useState } from "react";
import { aiLine } from "../lib/ai";
import { triggerText } from "../lib/fieldWords";
import { canInsertAfter, moveProblem, moveStep, stepList, type NewStep } from "../lib/steps";
import { readKeys, readQuestions } from "../lib/questions";
import { harnessTitle, listWords, nodeKindWord } from "../lib/words";
import type { AiSummary, Issue, Model } from "../types";
import { Icon, type IconName } from "./Icon";
import "../styles/steps.css";

const NEW_STEPS: { type: NewStep; uses?: string; icon: IconName; title: string; help: string }[] = [
  { type: "agent", icon: "agent", title: "Ask AI to do something", help: "Write, summarize, check or sort what came before" },
  { type: "gate", icon: "gate", title: "Wait for approval", help: "Nothing after it happens until a person says yes" },
  { type: "action", uses: "web.read", icon: "action", title: "Read a web page", help: "Get the text of a page or news feed for the next step" },
  { type: "action", uses: "file.save", icon: "action", title: "Save a file", help: "Keep a result as a document or table on this computer" },
  { type: "action", uses: "email.send", icon: "action", title: "Send an email", help: "From your own mail account" },
  { type: "action", icon: "action", title: "Something else", help: "Send a chat message, use Jira or GitHub, run a command" },
];

export function StepsView({
  model,
  ai,
  issues,
  selected,
  disabled,
  onSelect,
  onInsert,
  onRemove,
  onChange,
  onPipeline,
  onGraph,
  onDuplicate,
  onQuestions,
}: {
  model: Model;
  ai?: AiSummary | null;
  issues: Map<string, Issue[]>;
  selected?: string;
  /** the YAML tab has unsaved edits */
  disabled: boolean;
  onSelect: (id: string) => void;
  onInsert: (type: NewStep, after: string | null, uses?: string) => void;
  onRemove: (id: string) => void;
  onChange: (m: Model) => void;
  onPipeline: () => void;
  onGraph: () => void;
  onDuplicate: (id: string) => void;
  /** change what a run asks for; absent: this pipeline is started by chatting */
  onQuestions?: () => void;
}) {
  const steps = stepList(model);
  const asks = onQuestions ? readQuestions(model, readKeys(model, {})).map((q) => q.label) : [];
  const slot = (after: string | null) =>
    !disabled && canInsertAfter(model, after) ? <InsertHere onPick={(t, uses) => onInsert(t, after, uses)} last={after === steps.at(-1)?.id || !steps.length} /> : <span className="step-gap" />;
  return (
    <div className="steps-view" aria-label="pipeline steps">
      <div className="steps-inner">
        <button type="button" className="step-start" onClick={onPipeline}>
          <span className="muted small">When it runs</span>
          <span>{triggerText(model.trigger)}</span>
        </button>
        {onQuestions && (
          <p className="step-asks">
            <span className="muted">
              {asks.length ? `Asks for: ${listWords(asks.length > 4 ? [...asks.slice(0, 3), `${asks.length - 3} more`] : asks)}` : ""}
            </span>
            {!disabled && (
              <button type="button" className="link" onClick={onQuestions}>
                Edit questions
              </button>
            )}
          </p>
        )}
        {slot(null)}
        <ol className="step-list">
          {steps.map((s) => {
            const node = model.nodes.find((n) => n.id === s.id)!;
            const problems = issues.get(s.id) ?? [];
            const line = aiLine(node, model.defaults, ai);
            const up = moveProblem(model, s.id, -1);
            const down = moveProblem(model, s.id, 1);
            return (
              <Fragment key={s.id}>
                <li className={`step ${s.id === selected ? "on" : ""} ${problems.length ? "has-issues" : ""}`}>
                  <button type="button" className="step-main" aria-current={s.id === selected || undefined} onClick={() => onSelect(s.id)}>
                    <span className="step-n" aria-hidden="true">
                      {s.n}
                    </span>
                    <span className="step-text">
                      <span className="step-title">{s.title}</span>
                      {s.line && <span className="step-line">{s.line}</span>}
                      {s.excerpt && s.excerpt !== s.line && <span className="step-excerpt">{s.excerpt}</span>}
                      <span className="step-meta">
                        <Icon name={(s.type === "?" ? "circleDashed" : s.type) as IconName} />
                        {s.type === "agent" ? "AI step" : nodeKindWord(s.type)}
                        {line?.harness && ` · ${harnessTitle(line.harness)}`}
                        {line?.model && ` · ${line.model}`}
                      </span>
                      {s.ways.map((w) => (
                        <span key={w} className="step-way">
                          <Icon name="router" />
                          {w}
                        </span>
                      ))}
                      {problems.map((p, i) => (
                        <span key={i} className="step-problem">
                          <Icon name="alert" />
                          {p.message}
                        </span>
                      ))}
                    </span>
                  </button>
                  {!disabled && (
                    <span className="step-tools">
                      <Tool label={`Move ${s.title} up`} icon="chevronDown" flip why={up} onClick={() => onChange(moveStep(model, s.id, -1))} />
                      <Tool label={`Move ${s.title} down`} icon="chevronDown" why={down} onClick={() => onChange(moveStep(model, s.id, 1))} />
                      <Tool
                        label={`Copy ${s.title}`}
                        icon="copy"
                        why={s.type === "chat" ? "There is one chat step" : canInsertAfter(model, s.id) ? null : "Copy steps in the Graph tab: the way on branches here"}
                        onClick={() => onDuplicate(s.id)}
                      />
                      <Tool label={`Remove ${s.title}`} icon="x" why={null} onClick={() => onRemove(s.id)} />
                    </span>
                  )}
                </li>
                <li className="step-slot">{slot(s.id)}</li>
              </Fragment>
            );
          })}
        </ol>
        {!steps.length && <p className="muted">No steps yet. Add the first one above, or ask the Chat to build the pipeline for you.</p>}
        <p className="help">
          Choose a step to change it. For decisions, loops and steps that run side by side, use the{" "}
          <button type="button" className="link" onClick={onGraph}>
            Graph
          </button>
          .
        </p>
      </div>
    </div>
  );
}

function Tool({ label, icon, flip, why, onClick }: { label: string; icon: IconName; flip?: boolean; why: string | null; onClick: () => void }) {
  // aria-disabled instead of disabled: the reason stays reachable by keyboard and hover
  return (
    <button
      type="button"
      className={`icon-btn ${flip ? "flip" : ""}`}
      aria-label={why ? `${label} (${why})` : label}
      title={why ?? label}
      aria-disabled={why ? true : undefined}
      onClick={() => !why && onClick()}
    >
      <Icon name={icon} />
    </button>
  );
}

function InsertHere({ onPick, last }: { onPick: (t: NewStep, uses?: string) => void; last: boolean }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const first = useRef<HTMLButtonElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    first.current?.focus();
    const down = (e: PointerEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", down, true);
    return () => document.removeEventListener("pointerdown", down, true);
  }, [open]);
  return (
    <div
      className={`step-insert ${last ? "last" : ""} ${open ? "open" : ""}`}
      ref={box}
      onKeyDown={(e) => {
        if (e.key === "Escape" && open) {
          e.stopPropagation();
          setOpen(false);
          toggle.current?.focus();
        }
      }}
    >
      <button ref={toggle} type="button" aria-expanded={open} aria-label="Add a step here" onClick={() => setOpen((o) => !o)}>
        <Icon name="plus" />
        <span>Add a step</span>
      </button>
      {open && (
        <div className="step-kinds" role="group" aria-label="What should the new step do?">
          {NEW_STEPS.map((k, i) => (
            <button
              key={k.uses ?? k.type}
              ref={i === 0 ? first : undefined}
              type="button"
              onClick={() => {
                setOpen(false);
                onPick(k.type, k.uses);
              }}
            >
              <Icon name={k.icon} />
              <span>
                <span className="step-title">{k.title}</span>
                <span className="step-line">{k.help}</span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
