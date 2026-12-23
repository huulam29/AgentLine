// "Output fields" as a list (spec 018): a name, a kind and what to write there. The JSON schema
// behind it stays one click away, and is the only view of a schema the list can't show in full.
import { useEffect, useState } from "react";
import { fieldName, freeName, KINDS, readFields, toSchema, type AnswerField, type AnswerKind } from "../lib/answerFields";
import { Icon } from "./Icon";
import { JsonField } from "./fields";
import "../styles/step-edit.css";

export function AnswerFields({ value, onChange }: { value: unknown; onChange: (v: unknown) => void }) {
  const empty = value === undefined || value === "" || value === null;
  const fields = empty ? [] : readFields(value);
  const [json, setJson] = useState(false);
  if (fields === null || json)
    return (
      <div className="answer-fields">
        <JsonField value={value} onChange={onChange} />
        {fields !== null && (
          <button type="button" className="link" onClick={() => setJson(false)}>
            Back to the list
          </button>
        )}
      </div>
    );
  const save = (next: AnswerField[]) => onChange(next.length ? toSchema(next) : undefined);
  const edit = (i: number, patch: Partial<AnswerField>) => save(fields.map((f, k) => (k === i ? { ...f, ...patch } : f)));
  return (
    <div className="answer-fields">
      {fields.length > 0 && (
        <ul>
          {fields.map((f, i) => (
            // by position: renaming a field must not remount the box being typed in
            <li key={i} className="answer-field">
              <div className="answer-row">
                <Commit
                  label="Field name"
                  value={f.name}
                  clean={(t) => {
                    const n = fieldName(t);
                    return n ? freeName(n, fields.filter((_, k) => k !== i)) : f.name;
                  }}
                  onCommit={(name) => edit(i, { name })}
                />
                <select
                  aria-label={`Kind of ${f.name}`}
                  value={f.kind}
                  onChange={(e) => {
                    const kind = e.target.value as AnswerKind;
                    edit(i, { kind, options: kind === "choice" && !f.options.length ? ["yes", "no"] : f.options });
                  }}
                >
                  {KINDS.map((k) => (
                    <option key={k.kind} value={k.kind}>
                      {k.label}
                    </option>
                  ))}
                </select>
                <button type="button" className="icon-btn" aria-label={`Remove ${f.name}`} title={`Remove ${f.name}`} onClick={() => save(fields.filter((_, k) => k !== i))}>
                  <Icon name="x" />
                </button>
              </div>
              {f.kind === "choice" && (
                <Commit
                  label={`Answers allowed for ${f.name}, separated by commas`}
                  value={f.options.join(", ")}
                  placeholder="good, bad"
                  clean={(t) => [...new Set(t.split(",").map((x) => x.trim()).filter(Boolean))].join(", ") || f.options.join(", ")}
                  onCommit={(t) => edit(i, { options: t.split(", ") })}
                />
              )}
              <Commit
                label={`What to write in ${f.name}`}
                value={f.help}
                placeholder="What goes here (optional)"
                clean={(t) => t.trim()}
                onCommit={(help) => edit(i, { help })}
              />
              <label className="small muted">
                <input type="checkbox" checked={f.required} onChange={(e) => edit(i, { required: e.target.checked })} /> Always needed
              </label>
            </li>
          ))}
        </ul>
      )}
      <div className="row">
        <button
          type="button"
          onClick={() => save([...fields, { name: freeName("answer", fields), kind: "text", help: "", options: [], required: true }])}
        >
          <Icon name="plus" /> Add a field
        </button>
        <span className="spacer" />
        {!empty && (
          <button type="button" className="link" onClick={() => setJson(true)}>
            Edit as JSON
          </button>
        )}
      </div>
    </div>
  );
}

/** A text box that takes effect when you leave it or press Enter. */
function Commit({
  label,
  value,
  placeholder,
  clean,
  onCommit,
}: {
  label: string;
  value: string;
  placeholder?: string;
  clean: (typed: string) => string;
  onCommit: (v: string) => void;
}) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  return (
    <input
      type="text"
      aria-label={label}
      value={text}
      placeholder={placeholder}
      onChange={(e) => setText(e.target.value)}
      onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
      onBlur={() => {
        const next = clean(text);
        setText(next);
        if (next !== value) onCommit(next);
      }}
    />
  );
}
