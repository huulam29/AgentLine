// The Start run form (phase 56): one labelled field per top-level key of the pipeline's JSON
// template, so nobody has to type JSON. The JSON is built from the fields; "Edit as JSON"
// switches to the raw text for advanced users. Errors are plain sentences.

import { fieldLabel } from "./words";

export type FieldKind = "text" | "long" | "number" | "boolean" | "list" | "json";

export interface FormField {
  key: string;
  label: string;
  kind: FieldKind;
}

export type FormValues = Record<string, string | boolean>;

const LONG_KEY = /desc|body|detail|note|prompt|text|message|summary|content|instruction|request|question|brief|spec/i;

function kindOf(key: string, v: unknown): FieldKind {
  if (typeof v === "number") return "number";
  if (typeof v === "boolean") return "boolean";
  if (Array.isArray(v) && v.every((x) => typeof x === "string")) return "list";
  if (v !== null && typeof v === "object") return "json";
  if (typeof v === "string" && (v.length > 60 || v.includes("\n") || LONG_KEY.test(key))) return "long";
  return "text";
}

/** The form for a template; with no template, one text field per field the pipeline reads. */
export function formFields(template: Record<string, unknown> | null, readFields: string[] = []): FormField[] {
  const t = template ?? {};
  const keys = Object.keys(t).length
    ? Object.keys(t)
    : [...new Set(readFields.map((f) => f.replace(/^payload\./, "").split(".")[0]).filter(Boolean))];
  return keys.map((key) => ({ key, label: fieldLabel(key), kind: kindOf(key, key in t ? t[key] : "") }));
}

function show(kind: FieldKind, v: unknown): string | boolean {
  if (kind === "boolean") return v === true;
  if (v === undefined || v === null) return "";
  if (kind === "list") return Array.isArray(v) ? v.map(String).join("\n") : String(v);
  if (kind === "json") return JSON.stringify(v, null, 2);
  return String(v);
}

/** Field values from a payload (the template at first, or the JSON after "Edit as JSON"). */
export function valuesFrom(fields: FormField[], payload: Record<string, unknown>): FormValues {
  return Object.fromEntries(fields.map((f) => [f.key, show(f.kind, payload[f.key])]));
}

/** The payload the form describes, or the first problem in plain words. Keys of `base` that
 * have no field (nested extras from "Edit as JSON") are kept. */
export function payloadFrom(
  fields: FormField[],
  values: FormValues,
  base: Record<string, unknown> = {},
): { payload: Record<string, unknown> } | { error: string } {
  const out: Record<string, unknown> = { ...base };
  for (const f of fields) {
    const v = values[f.key];
    if (f.kind === "boolean") {
      out[f.key] = v === true;
      continue;
    }
    const s = typeof v === "string" ? v : "";
    if (f.kind === "number") {
      if (!s.trim()) {
        out[f.key] = null;
        continue;
      }
      const n = Number(s.trim());
      if (!Number.isFinite(n)) return { error: `"${f.label}" must be a number, like 3 or 2.5.` };
      out[f.key] = n;
    } else if (f.kind === "list") {
      out[f.key] = s
        .split("\n")
        .map((x) => x.trim())
        .filter(Boolean);
    } else if (f.kind === "json") {
      if (!s.trim()) {
        out[f.key] = null;
        continue;
      }
      try {
        out[f.key] = JSON.parse(s);
      } catch (e) {
        return { error: `"${f.label}" isn't valid: ${jsonProblem(s, e as Error)}` };
      }
    } else {
      out[f.key] = s;
    }
  }
  return { payload: out };
}

/** A JSON.parse error as a sentence with the line and column. */
export function jsonProblem(text: string, e: Error): string {
  const msg = e.message;
  const pos = /position (\d+)/.exec(msg);
  let where = "";
  if (pos) {
    const before = text.slice(0, Number(pos[1]));
    const line = before.split("\n").length;
    const col = before.length - before.lastIndexOf("\n");
    where = ` (line ${line}, column ${col})`;
  }
  let what = "something isn't written the JSON way";
  const atEnd = pos !== null && Number(pos[1]) >= text.trimEnd().length;
  if (atEnd || /Unexpected end|end of (JSON|data)/i.test(msg)) what = "it ends too early: a closing }, ] or quote is missing";
  else if (/Expected (double-quoted )?property name/i.test(msg)) {
    what = /,\s*}/.test(text) ? "there is a comma before a closing }" : 'a field name must be in double quotes, like "title"';
  } else if (/Expected ':'/i.test(msg)) what = "a colon (:) is missing after a field name";
  else if (/Unexpected non-whitespace|after JSON/i.test(msg)) what = "there is extra text after the end";
  else if (/control character/i.test(msg)) what = "a text value has a line break inside its quotes (write \\n)";
  else if (/Expected ',' or '[}\]]'/i.test(msg)) what = "a comma is missing between two values";
  else if (/Unexpected token|not valid JSON/i.test(msg)) what = "there is a character that doesn't belong there (text needs double quotes)";
  return `${what}${where}.`;
}

/** The raw JSON text of "Edit as JSON" as a payload, or what's wrong with it. */
export function parsePayloadText(text: string): { payload: Record<string, unknown> } | { error: string } {
  if (!text.trim()) return { payload: {} };
  let v: unknown;
  try {
    v = JSON.parse(text);
  } catch (e) {
    return { error: `The JSON has a mistake: ${jsonProblem(text, e as Error)}` };
  }
  if (typeof v !== "object" || v === null || Array.isArray(v)) {
    return { error: "The input must be a set of named fields in curly braces: { … }." };
  }
  return { payload: v as Record<string, unknown> };
}

/** Text fields still empty, by label: shown as a reminder (starting is still allowed). */
export function emptyLabels(fields: FormField[], values: FormValues): string[] {
  return fields
    .filter((f) => (f.kind === "text" || f.kind === "long") && !String(values[f.key] ?? "").trim())
    .map((f) => f.label);
}
