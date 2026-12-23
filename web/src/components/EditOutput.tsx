// The boxes to correct an AI step's output in, before approving it (spec 028; lib/edits.ts).
import { useId, useState } from "react";
import { fieldKind, itemsFrom, setAt, type Path } from "../lib/edits";
import { fieldLabel } from "../lib/words";
import { ValueView } from "./RunResult";
import "../styles/edit-output.css";

function TextBox({ id, value, onChange }: { id: string; value: string; onChange: (v: string) => void }) {
  if (!value.includes("\n") && value.length < 70) return <input id={id} value={value} onChange={(e) => onChange(e.target.value)} />;
  const rows = value.split("\n").reduce((n, l) => n + 1 + Math.floor(l.length / 80), 0);
  return <textarea id={id} rows={Math.min(Math.max(rows, 2), 24)} value={value} onChange={(e) => onChange(e.target.value)} />;
}

/** Keeps what was typed while it isn't a number yet; the value is NaN until then. */
function NumberBox({ id, value, onChange }: { id: string; value: number; onChange: (v: number) => void }) {
  const [text, setText] = useState(String(value));
  const bad = !text.trim() || !Number.isFinite(Number(text));
  return (
    <>
      <input
        id={id}
        inputMode="decimal"
        value={text}
        aria-invalid={bad}
        onChange={(e) => {
          setText(e.target.value);
          onChange(e.target.value.trim() ? Number(e.target.value) : NaN);
        }}
      />
      {bad && <span className="small issue">This has to be a number.</span>}
    </>
  );
}

function LinesBox({ id, value, onChange }: { id: string; value: string[]; onChange: (v: string[]) => void }) {
  const [text, setText] = useState(value.join("\n"));
  return (
    <textarea
      id={id}
      rows={Math.min(value.length + 1, 16)}
      value={text}
      aria-describedby={`${id}-help`}
      onChange={(e) => {
        setText(e.target.value);
        onChange(itemsFrom(e.target.value));
      }}
    />
  );
}

/** One value and what is in it. `kindOf`: the value as the step wrote it, so that a box doesn't turn
 * into another one while someone types in it. */
function Edit({ value, kindOf, label, path, onChange }: { value: unknown; kindOf: unknown; label: string; path: Path; onChange: (p: Path, v: unknown) => void }) {
  const id = useId();
  const kind = fieldKind(kindOf);
  if (kind === "fields" || kind === "items") {
    const inner = Object.entries(kindOf as object).map(([k, was]) => {
      const key = kind === "items" ? Number(k) : k;
      return (
        <Edit
          key={k}
          value={(value as Record<string | number, unknown>)[key]}
          kindOf={was}
          label={kind === "items" ? `${label ? `${label} ` : ""}${Number(k) + 1}` : fieldLabel(k)}
          path={[...path, key]}
          onChange={onChange}
        />
      );
    });
    if (!label) return <>{inner}</>;
    return (
      <fieldset className="edit-group">
        <legend>{label}</legend>
        {inner}
      </fieldset>
    );
  }
  const set = (v: unknown) => onChange(path, v);
  if (kind === "yes-no")
    return (
      <label className="edit-field edit-check">
        <input type="checkbox" checked={value as boolean} onChange={(e) => set(e.target.checked)} /> {label || "Yes"}
      </label>
    );
  if (kind === "fixed")
    return (
      <div className="edit-field">
        {label && <span className="field-name">{label}</span>}
        <ValueView value={value} depth={1} />
      </div>
    );
  return (
    <div className="edit-field">
      <label htmlFor={id} className={label ? "field-name" : "sr-only"}>
        {label || "Text"}
      </label>
      {kind === "text" && <TextBox id={id} value={value as string} onChange={set} />}
      {kind === "number" && <NumberBox id={id} value={value as number} onChange={set} />}
      {kind === "lines" && (
        <>
          <LinesBox id={id} value={value as string[]} onChange={set} />
          <span className="small muted" id={`${id}-help`}>
            One per line
          </span>
        </>
      )}
    </div>
  );
}

export function EditOutput({ title, was, value, onChange }: { title: string; was: unknown; value: unknown; onChange: (v: unknown) => void }) {
  return (
    <div className="edit-output">
      {title && <h4>{title}</h4>}
      <Edit value={value} kindOf={was} label="" path={[]} onChange={(p, v) => onChange(setAt(value, p, v))} />
    </div>
  );
}
