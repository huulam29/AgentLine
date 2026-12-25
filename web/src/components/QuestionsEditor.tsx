// The questions Start a run asks, as a list to edit beside the form they make (phase 92). Used by
// the editor ("Edit questions") and by Start from scratch.
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { promptFile } from "../lib/prompts";
import {
  mention,
  moveQuestion,
  newQuestion,
  QUESTION_KINDS,
  questionProblems,
  readKeys,
  readQuestions,
  toFields,
  usedBy,
  writeQuestions,
  type Question,
  type QuestionKind,
} from "../lib/questions";
import { startForm } from "../lib/startForm";
import { nodeTitle } from "../lib/titles";
import { listWords } from "../lib/words";
import type { Model, StartInfo } from "../types";
import { Icon } from "./Icon";
import { Modal } from "./Modal";
import { StartForm } from "./StartRun";
import { useStepTexts } from "./StepText";
import "../styles/questions.css";

export function QuestionsEditor({
  questions,
  onChange,
  problems,
  whyKept,
}: {
  questions: Question[];
  onChange: (qs: Question[]) => void;
  /** shown under a question, by position */
  problems?: Map<number, string>;
  /** why a question can't be removed, or null */
  whyKept?: (q: Question) => string | null;
}) {
  const list = useRef<HTMLOListElement>(null);
  const added = useRef(false);
  const [kept, setKept] = useState<{ i: number; why: string } | null>(null);
  useEffect(() => {
    if (!added.current) return;
    added.current = false;
    list.current?.querySelector<HTMLInputElement>("li:last-child .question-label")?.focus();
  }, [questions.length]);
  const edit = (i: number, patch: Partial<Question>) => onChange(questions.map((q, k) => (k === i ? { ...q, ...patch } : q)));
  const change = (qs: Question[]) => {
    setKept(null);
    onChange(qs);
  };
  return (
    <div className="questions">
      {!questions.length && <p className="muted">Nothing yet: a run starts without asking anything.</p>}
      <ol ref={list}>
        {questions.map((q, i) => (
          <QuestionRow
            key={q.key || `new-${i}`}
            q={q}
            n={i + 1}
            last={i === questions.length - 1}
            problem={kept?.i === i ? kept.why : problems?.get(i)}
            onEdit={(patch) => edit(i, patch)}
            onMove={(dir) => change(moveQuestion(questions, i, dir))}
            onRemove={() => {
              const why = whyKept?.(q);
              if (why) setKept({ i, why });
              else change(questions.filter((_, k) => k !== i));
            }}
          />
        ))}
      </ol>
      <button
        type="button"
        onClick={() => {
          added.current = true;
          change([...questions, newQuestion()]);
        }}
      >
        <Icon name="plus" /> Add a question
      </button>
    </div>
  );
}

function QuestionRow({
  q,
  n,
  last,
  problem,
  onEdit,
  onMove,
  onRemove,
}: {
  q: Question;
  n: number;
  last: boolean;
  problem?: string;
  onEdit: (patch: Partial<Question>) => void;
  onMove: (dir: -1 | 1) => void;
  onRemove: () => void;
}) {
  const id = useId();
  const name = q.label.trim() || `question ${n}`;
  // as typed: cutting "A, " into its answers would eat the comma
  const [choices, setChoices] = useState(q.choices.join(", "));
  return (
    <li className="question">
      <div className="question-head">
        <input
          className="question-label"
          value={q.label}
          maxLength={200}
          aria-label={`Question ${n}`}
          aria-invalid={problem ? true : undefined}
          aria-describedby={problem ? `${id}-problem` : undefined}
          placeholder="What do you want to ask?"
          onChange={(e) => onEdit({ label: e.target.value })}
        />
        <button type="button" className="icon-btn flip" disabled={n === 1} aria-label={`Move ${name} up`} title="Move up" onClick={() => onMove(-1)}>
          <Icon name="chevronDown" />
        </button>
        <button type="button" className="icon-btn" disabled={last} aria-label={`Move ${name} down`} title="Move down" onClick={() => onMove(1)}>
          <Icon name="chevronDown" />
        </button>
        <button type="button" className="icon-btn" aria-label={`Remove ${name}`} title="Remove" onClick={onRemove}>
          <Icon name="x" />
        </button>
      </div>
      <div className="question-kind">
        <select value={q.kind} aria-label={`Kind of answer to ${name}`} onChange={(e) => onEdit({ kind: e.target.value as QuestionKind })}>
          {QUESTION_KINDS.map((k) => (
            <option key={k.kind} value={k.kind}>
              {k.label}
            </option>
          ))}
        </select>
        {q.kind !== "yes-no" && (
          <label className="small">
            <input type="checkbox" checked={q.required} onChange={(e) => onEdit({ required: e.target.checked })} /> Must be answered
          </label>
        )}
      </div>
      {q.kind === "choice" && (
        <input
          value={choices}
          aria-label={`Answers to pick from for ${name}, separated by commas`}
          placeholder="Friendly, Formal, Short"
          onChange={(e) => {
            setChoices(e.target.value);
            onEdit({ choices: e.target.value.split(",") });
          }}
        />
      )}
      <input
        value={q.help}
        aria-label={`Hint for ${name}`}
        placeholder="A hint shown under the question (optional)"
        onChange={(e) => onEdit({ help: e.target.value })}
      />
      {problem && (
        <span className="issue small" id={`${id}-problem`} role="alert">
          {problem}
        </span>
      )}
    </li>
  );
}

/** The form these questions make, to try out: nothing is started. */
export function QuestionsPreview({ questions }: { questions: Question[] }) {
  const fields = useMemo(() => {
    const { questions: qs, fields: f } = toFields(questions.map((q, i) => ({ ...q, label: q.label.trim() || `Question ${i + 1}` })));
    const form = qs.map((q) => ({ name: q.key, ...f[q.key] }));
    // what each box starts with, as pipeline/spec.py blank() has it
    const template = Object.fromEntries(qs.map((q) => [q.key, f[q.key].default ?? (q.kind === "choice" ? (f[q.key].choices?.[0] ?? "") : q.kind === "list" ? [] : "")]));
    return startForm({ input: "json", template, fields: [], form } as unknown as StartInfo);
  }, [questions]);
  const [values, setValues] = useState(fields.values);
  if (!fields.fields.length) return <p className="muted">No questions: Run starts at once.</p>;
  return <StartForm fields={fields.fields} values={{ ...fields.values, ...values }} onChange={setValues} />;
}

/** Edit the questions of the pipeline that is open in the editor. */
export function QuestionsDialog({ model, onChange, onClose }: { model: Model; onChange: (m: Model) => void; onClose: () => void }) {
  const texts = useStepTexts();
  const paths = useMemo(() => [...new Set(model.nodes.map((n) => promptFile(n.fields.prompt)).filter((p): p is string => p !== null))], [model.nodes]);
  const load = texts?.load;
  useEffect(() => paths.forEach((p) => load?.(p)), [paths, load]);
  const ready = !texts || paths.every((p) => texts.files[p]);
  return (
    <Modal title="What a run asks for" wide onClose={onClose}>
      <p className="muted">These are the questions Start a run shows. The steps use the answers.</p>
      {ready ? <QuestionsForm model={model} onChange={onChange} onClose={onClose} /> : <p className="muted">Loading…</p>}
    </Modal>
  );
}

function QuestionsForm({ model, onChange, onClose }: { model: Model; onChange: (m: Model) => void; onClose: () => void }) {
  const texts = useStepTexts();
  const files = Object.fromEntries(Object.entries(texts?.files ?? {}).map(([p, f]) => [p, f.text]));
  const [questions, setQuestions] = useState(() => readQuestions(model, readKeys(model, files)));
  const [tell, setTell] = useState(true);
  const [tried, setTried] = useState(false);
  const problems = questionProblems(questions);
  const ai = model.nodes.find((n) => n.type === "agent");
  const target = ai && promptFile(ai.fields.prompt);
  // the instructions can be added to when they're text we can read
  const canTell = !!ai && (target ? !texts?.files[target]?.error : typeof ai.fields.prompt === "string" || ai.fields.prompt === undefined);
  const fresh = questions.filter((q) => !q.key);
  const done = () => {
    setTried(true);
    if (problems.size) return;
    const made = toFields(questions, readKeys(model, files));
    let next = writeQuestions(model, made.fields);
    const add = made.questions.filter((_, i) => !questions[i].key);
    // "one box of text" reaches the AI by itself; as a named answer it has to be read by name
    const text = made.questions.find((q) => q.key === "text");
    if (model.start?.input === "text" && next.start?.input !== "text" && text && !usedBy(model, files, "text").length) add.unshift(text);
    if (tell && canTell && ai && add.length) {
      if (target) texts?.set(target, mention(files[target] ?? "", add));
      else next = { ...next, nodes: next.nodes.map((n) => (n.id === ai.id ? { ...n, fields: { ...n.fields, prompt: mention(String(ai.fields.prompt ?? ""), add) } } : n)) };
    }
    onChange(next);
    onClose();
  };
  return (
    <>
      <div className="questions-split">
        <QuestionsEditor
          questions={questions}
          onChange={setQuestions}
          problems={tried ? problems : undefined}
          whyKept={(q) => {
            const by = q.key ? usedBy(model, files, q.key) : [];
            return by.length ? `${listWords(by)} ${by.length === 1 ? "uses" : "use"} this answer. Take it out of the step first.` : null;
          }}
        />
        <section className="questions-preview" aria-label="How it will look">
          <h3>How it will look</h3>
          <QuestionsPreview questions={questions} />
        </section>
      </div>
      {fresh.length > 0 && canTell && ai && (
        <label>
          <input type="checkbox" checked={tell} onChange={(e) => setTell(e.target.checked)} /> Add the new {fresh.length === 1 ? "answer" : "answers"} to the
          instructions of {nodeTitle(ai)}, so the AI reads {fresh.length === 1 ? "it" : "them"}
        </label>
      )}
      <div className="modal-foot">
        <button type="button" onClick={onClose}>
          Cancel
        </button>
        <button type="button" className="primary" onClick={done}>
          Done
        </button>
      </div>
    </>
  );
}
