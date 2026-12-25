// An action step's picker and options (spec 019): plain labels and one field per option.
import { actionGroups, otherOptions, paramText } from "../lib/actions";
import type { ActionParam, NodeTypes } from "../types";
import type { ValueGroup } from "../lib/values";
import { JsonField, MapField } from "./fields";
import { Instructions } from "./Instructions";

export function ActionPicker({ value, types, onPick }: { value: unknown; types: NodeTypes; onPick: (name: string) => void }) {
  const now = typeof value === "string" ? value : "";
  const info = types.action_info?.[now];
  return (
    <>
      <select value={now} aria-label="Action" onChange={(e) => onPick(e.target.value)}>
        {!now && <option value="">Choose…</option>}
        {now && !types.actions.includes(now) && <option value={now}>{now}</option>}
        {actionGroups(types.action_info, types.actions).map((g) => (
          <optgroup key={g.group} label={g.group}>
            {g.items.map((a) => (
              <option key={a.name} value={a.name}>
                {a.title}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
      {info?.help && <span className="help">{info.help}</span>}
    </>
  );
}

export function ActionOptions({
  params,
  value,
  values,
  onChange,
}: {
  params: ActionParam[];
  value: unknown;
  values: ValueGroup[];
  /** `uses`: a value just put in, so the step also reads the output it comes from */
  onChange: (v: unknown, uses?: string) => void;
}) {
  if (value !== undefined && value !== null && (typeof value !== "object" || Array.isArray(value))) return <JsonField value={value} onChange={onChange} />;
  const now = (value ?? {}) as Record<string, unknown>;
  const set = (name: string, v: unknown, uses?: string) => {
    const next = { ...now };
    if (v === undefined || v === "") delete next[name];
    else next[name] = v;
    onChange(Object.keys(next).length ? next : undefined, uses);
  };
  const others = otherOptions(params, now);
  return (
    <div className="action-options">
      {params.map((p) => (
        <div key={p.name} className="action-option" role="group" aria-label={p.label}>
          <span className="field-name">
            {p.label}
            {p.required && <span className="req">*</span>}
          </span>
          <Option param={p} value={now[p.name]} values={values} onChange={(v, uses) => set(p.name, v, uses)} />
          {p.help && <span className="help">{p.help}</span>}
        </div>
      ))}
      {Object.keys(others).length > 0 && (
        <div className="action-option" role="group" aria-label="Other options">
          <span className="field-name">Other options</span>
          <MapField value={others} onChange={(v) => onChange({ ...Object.fromEntries(Object.entries(now).filter(([k]) => !(k in others))), ...((v as object) ?? {}) })} />
        </div>
      )}
    </div>
  );
}

function Option({ param: p, value, values, onChange }: { param: ActionParam; value: unknown; values: ValueGroup[]; onChange: (v: unknown, uses?: string) => void }) {
  if (p.kind === "choice")
    return (
      <select value={typeof value === "string" ? value : (p.options?.[0]?.[0] ?? "")} aria-label={p.label} onChange={(e) => onChange(e.target.value === p.options?.[0]?.[0] ? undefined : e.target.value)}>
        {p.options?.map(([v, label]) => (
          <option key={v} value={v}>
            {label}
          </option>
        ))}
      </select>
    );
  const text = paramText(value);
  if (text === null) return <JsonField value={value} onChange={onChange} />;
  if (p.plain) return <input type="text" value={text} aria-label={p.label} placeholder={p.placeholder} onChange={(e) => onChange(e.target.value)} />;
  const long = p.kind === "long";
  return (
    <Instructions
      plain
      value={text}
      rows={long ? 4 : 1}
      label={p.label}
      placeholder={p.placeholder ?? ""}
      values={values}
      onChange={(v, uses) => onChange(long || typeof v !== "string" ? v : v.replace(/\s*\n\s*/g, " "), uses)}
    />
  );
}
