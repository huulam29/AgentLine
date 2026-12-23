// The Start run form (phase 56): one labelled field per top-level key of the pipeline's JSON
// template, so nobody has to type JSON. The JSON is built from the fields; "Edit as JSON"
// switches to the raw text for advanced users. Errors are plain sentences.

import type { FormQuestion, StartInfo } from "../types";
import { fieldLabel, listWords } from "./words";

export type FieldKind = "text" | "long" | "choice" | "number" | "boolean" | "list" | "json";

export interface FormField {
  key: string;
  label: string;
  kind: FieldKind;
  /** the rest comes from the pipeline's own form (`start.fields`) */
  help?: string;
  choices?: string[];
  /** true: a start needs an answer; false: shown as optional; absent: nobody said */
  required?: boolean;
  example?: unknown;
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

function described(q: FormQuestion): FormField {
  const f: FormField = {
    key: q.name,
    label: q.label ?? fieldLabel(q.name),
    kind: q.kind === "yes-no" ? "boolean" : q.kind,
    required: q.required,
  };
  if (q.help) f.help = q.help;
  if (q.choices) f.choices = q.choices;
  if (q.example !== undefined) f.example = q.example;
  return f;
}

/** The form for a template: the pipeline's own questions (`form`) first, then one field per other
 * key. With neither, one text field per field the pipeline reads. */
export function formFields(
  template: Record<string, unknown> | null,
  readFields: string[] = [],
  form: FormQuestion[] = [],
): FormField[] {
  if (form.length) {
    const asked = form.map(described);
    const rest = Object.keys(template ?? {}).filter((k) => !asked.some((f) => f.key === k));
    return [...asked, ...rest.map((key) => ({ key, label: fieldLabel(key), kind: kindOf(key, (template ?? {})[key]) }))];
  }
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

/** The form of any pipeline that isn't started by chatting, with its first values: what
 * <StartForm> (components/StartRun.tsx) shows. A text pipeline has one box, `text`. */
export function startForm(info: StartInfo): { fields: FormField[]; values: FormValues; base: Record<string, unknown> } {
  const base = info.input === "json" ? (info.template ?? {}) : {};
  const fields =
    info.input === "text"
      ? info.form?.length
        ? info.form.map(described)
        : [{ key: "text", label: "Input", kind: "long" as const, required: true, help: "Paste or type the text this pipeline works on, or add a file." }]
      : formFields(info.template, info.fields, info.form);
  return { fields, values: valuesFrom(fields, base), base };
}

/** The required questions nobody answered yet. */
export function unanswered(fields: FormField[], values: FormValues): FormField[] {
  return fields.filter((f) => f.required && f.kind !== "boolean" && !String(values[f.key] ?? "").trim());
}

/** 'Fill in "Your notes" first.' */
export function unansweredError(missing: FormField[]): string {
  return `Fill in ${listWords(missing.map((f) => `"${f.label}"`))} first.`;
}

export function hasExample(fields: FormField[]): boolean {
  return fields.some((f) => f.example !== undefined);
}

/** The values with the pipeline's own example filled in. */
export function withExample(fields: FormField[], values: FormValues): FormValues {
  const out = { ...values };
  for (const f of fields) if (f.example !== undefined) out[f.key] = show(f.kind, f.example);
  return out;
}

/** Text fields still empty, by label: shown as a reminder (starting is still allowed). Fields
 * the pipeline describes say themselves whether they are optional. */
export function emptyLabels(fields: FormField[], values: FormValues): string[] {
  return fields
    .filter((f) => f.required === undefined && (f.kind === "text" || f.kind === "long") && !String(values[f.key] ?? "").trim())
    .map((f) => f.label);
}
