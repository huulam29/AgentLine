// Instructions as text you write (spec 018), wherever they're kept: in the pipeline file, or in a
// file next to it. Values from earlier steps are picked from a list, not typed.
import { useEffect, useRef, useState } from "react";
import { insertValue, type ValueGroup } from "../lib/values";
import { Icon } from "./Icon";
import { useStepTexts } from "./StepText";
import "../styles/step-edit.css";

const PROMPT_FILE = /^[\w./-]+\.(md|txt|tmpl|prompt|j2)$/;

/** The file a prompt value names (`{file: x}` or a bare path), or null for inline text. */
export function promptFile(value: unknown): string | null {
  if (value && typeof value === "object" && "file" in value) return String((value as { file: unknown }).file);
  return typeof value === "string" && PROMPT_FILE.test(value.trim()) ? value.trim() : null;
}

export function Instructions({
  value,
  onChange,
  values = [],
  stepId,
  rows = 8,
  label = "Instructions",
  placeholder = "Say what the AI should do, in your own words.",
  plain = false,
}: {
  value: unknown;
  /** `uses`: the value just put in, so the step also reads the output it comes from */
  onChange: (v: unknown, uses?: string) => void;
  values?: ValueGroup[];
  stepId?: string;
  rows?: number;
  label?: string;
  placeholder?: string;
  /** never the name of a file that holds the text */
  plain?: boolean;
}) {
  const texts = useStepTexts();
  const path = plain ? null : promptFile(value);
  const file = path !== null ? texts?.files[path] : undefined;
  const outside = path !== null ? (file?.text ?? "") : typeof value === "string" ? value : "";
  const [text, setText] = useState(outside);
  const [moving, setMoving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const cursor = useRef<number | null>(null);
  useEffect(() => setText(outside), [outside, path]);
  const load = texts?.load;
  useEffect(() => {
    if (path !== null && !file) load?.(path);
  }, [path, file, load]);
  useEffect(() => {
    if (cursor.current === null || !box.current) return;
    box.current.focus();
    box.current.setSelectionRange(cursor.current, cursor.current);
    cursor.current = null;
  }, [text]);

  const write = (t: string, uses?: string) => {
    if (path !== null) {
      texts?.set(path, t);
      if (uses) onChange(value, uses);
    } else onChange(t || undefined, uses);
  };
  const put = (p: string) => {
    const el = box.current;
    const r = insertValue(text, el?.selectionStart ?? text.length, el?.selectionEnd ?? text.length, p);
    cursor.current = r.at;
    setText(r.text);
    write(r.text, p);
  };
  const waiting = path !== null && !file;
  return (
    <div className="instructions">
      <textarea
        ref={box}
        rows={rows}
        value={text}
        aria-label={label}
        disabled={waiting || !!file?.error}
        placeholder={waiting ? "Loading…" : placeholder}
        onChange={(e) => {
          setText(e.target.value);
          if (path !== null) texts?.set(path, e.target.value);
        }}
        onBlur={() => path === null && text !== outside && write(text)}
      />
      {file?.error && <span className="issue">{file.error}</span>}
      {values.length > 0 && !file?.error && (
        <details className="use-values">
          <summary>Put in a value</summary>
          {values.map((g) => (
            <div key={g.title} className="use-group" role="group" aria-label={g.title}>
              <span className="muted small">{g.title}</span>
              {g.items.map((i) => (
                <button
                  key={i.path}
                  type="button"
                  className="use-value"
                  title={`Puts {{${i.path}}} at the cursor`}
                  // keep the cursor where it is in the text
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => put(i.path)}
                >
                  <Icon name="plus" />
                  {i.label}
                </button>
              ))}
            </div>
          ))}
        </details>
      )}
      {texts && stepId && (
        <span className="kept small muted">
          {path !== null ? (
            <>
              Kept in <code>{path}</code>
              <button type="button" className="link" disabled={waiting || !!file?.error} onClick={() => onChange(text || undefined)}>
                Move into the pipeline file
              </button>
            </>
          ) : (
            text.length > 400 && (
              <button
                type="button"
                className="link"
                disabled={moving}
                onClick={async () => {
                  setMoving(true);
                  setError(null);
                  try {
                    const p = await texts.free(stepId);
                    texts.set(p, text);
                    onChange(p);
                  } catch (e) {
                    setError((e as Error).message);
                  } finally {
                    setMoving(false);
                  }
                }}
              >
                Move into its own file
              </button>
            )
          )}
          {error && <span className="issue">{error}</span>}
        </span>
      )}
    </div>
  );
}
