// The questions Start a run asks (`start.fields`), as a list a person edits (phase 92). A key is
// what steps read (`{{payload.key}}`): it is made from the first label and never changes after.
import type { FormQuestion, Model } from "../types";
import type { FormField } from "./startForm";
import { formFields } from "./startForm";
import { startInput } from "./start";
import { nodeTitle } from "./titles";

export type QuestionKind = FormQuestion["kind"];

export interface Question {
  /** "" until it is saved for the first time */
  key: string;
  label: string;
  kind: QuestionKind;
  help: string;
  required: boolean;
  choices: string[];
  /** kept as they are in the file: the dialog doesn't change them */
  default?: unknown;
  example?: unknown;
}

export const QUESTION_KINDS: { kind: QuestionKind; label: string }[] = [
  { kind: "text", label: "A short answer" },
  { kind: "long", label: "A long text or a file" },
  { kind: "choice", label: "Pick one of several" },
  { kind: "yes-no", label: "Yes or no" },
  { kind: "number", label: "A number" },
  { kind: "list", label: "A list, one per line" },
];

export const newQuestion = (label = "", kind: QuestionKind = "text"): Question => ({
  key: "",
  label,
  kind,
  help: "",
  required: false,
  choices: [],
});

const RESERVED = "feedback"; // set by "Try again with this feedback"

/** "What's the date?" -> "what_s_the_date"; "日付" -> "question_1". */
export function keyFor(label: string, taken: Iterable<string>): string {
  const used = new Set(taken);
  let base = label
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 40)
    .replace(/_+$/, "");
  if (!base) {
    for (let i = 1; ; i++) if (!used.has(`question_${i}`)) return `question_${i}`;
  }
  if (/^\d/.test(base)) base = `q_${base}`;
  if (!used.has(base) && base !== RESERVED) return base;
  for (let i = 2; ; i++) if (!used.has(`${base}_${i}`)) return `${base}_${i}`;
}

const KIND_OF: Partial<Record<FormField["kind"], QuestionKind>> = { boolean: "yes-no" };

/** The questions as they are now. A pipeline without its own form asks for what its steps read
 * (`reads`: payload names); a pipeline that takes one text has one long question. */
export function readQuestions(model: Model, reads: string[] = []): Question[] {
  const own = model.start?.fields;
  if (own && Object.keys(own).length)
    return Object.entries(own).map(([key, f]) => ({
      ...newQuestion(f?.label ?? "", f?.kind ?? (f?.choices ? "choice" : "text")),
      key,
      label: f?.label || formFields({ [key]: "" })[0].label,
      help: f?.help ?? "",
      required: f?.required ?? false,
      choices: f?.choices ?? [],
      ...(f?.default !== undefined && { default: f.default }),
      ...(f?.example !== undefined && { example: f.example }),
    }));
  if (startInput(model) === "text") return [{ ...newQuestion("Input", "long"), key: "text", required: true }];
  const template = model.start?.template ?? null;
  return formFields(template, reads)
    .filter((f) => f.kind !== "json" && f.key !== RESERVED)
    .map((f) => {
      const v = template?.[f.key];
      const set = v !== undefined && v !== null && v !== "" && !(Array.isArray(v) && !v.length);
      return { ...newQuestion(f.label, KIND_OF[f.kind] ?? (f.kind as QuestionKind)), key: f.key, ...(set && { default: v }) };
    });
}

/** What's wrong with the questions, by position, in plain words. */
export function questionProblems(qs: Question[]): Map<number, string> {
  const out = new Map<number, string>();
  const labels = new Map<string, number>();
  qs.forEach((q, i) => {
    const label = q.label.trim().toLowerCase();
    if (!label) out.set(i, "Write the question.");
    else if (/\{\{|\}\}/.test(q.label + q.help)) out.set(i, "Leave out double curly braces.");
    else if (labels.has(label)) out.set(i, "This question is already in the list.");
    else if (q.kind === "choice" && cleanChoices(q.choices).length < 2) out.set(i, "Give at least two answers to pick from.");
    labels.set(label, i);
  });
  return out;
}

export const cleanChoices = (choices: string[]): string[] => [...new Set(choices.map((c) => c.trim()).filter(Boolean))];

/** A default or example that fits the kind the question has now. */
function fits(kind: QuestionKind, v: unknown, choices: string[]): boolean {
  if (kind === "number") return typeof v === "number";
  if (kind === "yes-no") return typeof v === "boolean";
  if (kind === "list") return Array.isArray(v) && v.every((x) => typeof x === "string");
  if (kind === "choice") return typeof v === "string" && choices.includes(v);
  return typeof v === "string";
}

/** The questions with a key each, and as the file has them. `used`: names steps already read. */
export function toFields(qs: Question[], used: Iterable<string> = []): { questions: Question[]; fields: NonNullable<NonNullable<Model["start"]>["fields"]> } {
  const taken = new Set([...used, ...qs.map((q) => q.key).filter(Boolean)]);
  const questions = qs.map((q) => {
    if (q.key) return q;
    const key = keyFor(q.label, taken);
    taken.add(key);
    return { ...q, key };
  });
  const fields = Object.fromEntries(
    questions.map((q) => {
      const choices = cleanChoices(q.choices);
      return [
        q.key,
        {
          label: q.label.trim(),
          kind: q.kind,
          ...(q.help.trim() && { help: q.help.trim() }),
          ...(q.required && q.kind !== "yes-no" && { required: true }),
          ...(q.kind === "choice" && { choices }),
          ...(q.default !== undefined && fits(q.kind, q.default, choices) && { default: q.default }),
          ...(q.example !== undefined && fits(q.kind, q.example, choices) && { example: q.example }),
        },
      ];
    }),
  );
  return { questions, fields };
}

/** Put the edited questions into the pipeline. One plain text stays as it is; anything else
 * becomes named answers, where `{{payload.text}}` still reads the first box. */
export function writeQuestions(model: Model, fields: ReturnType<typeof toFields>["fields"]): Model {
  const keys = Object.keys(fields);
  const start = { ...(model.start ?? {}) };
  const oneText = start.input === "text" && keys.length === 1 && keys[0] === "text" && fields.text?.kind === "long";
  if (!oneText) delete start.input;
  if (start.template) {
    // a question carries its own first value now; what isn't a question stays in the template
    const rest = Object.fromEntries(Object.entries(start.template).filter(([k]) => !(k in fields)));
    if (Object.keys(rest).length) start.template = rest;
    else delete start.template;
  }
  if (keys.length) start.fields = fields;
  else delete start.fields;
  return { ...model, start: Object.keys(start).length ? start : null };
}

const reading = (key: string) => new RegExp(`payload\\.${key}(?![\\w-])`);

/** All a step says: its settings, and the instructions it keeps in a file. */
function said(n: Model["nodes"][number], files: Record<string, string>): string {
  const own = JSON.stringify(n.fields);
  return own + Object.entries(files).filter(([path]) => own.includes(path)).map(([, text]) => text).join("\n");
}

/** The steps that use an answer, by title. */
export function usedBy(model: Model, files: Record<string, string>, key: string): string[] {
  const at = reading(key);
  return model.nodes.filter((n) => at.test(said(n, files))).map(nodeTitle);
}

/** Every answer the steps read. */
export function readKeys(model: Model, files: Record<string, string>): string[] {
  const out = new Set<string>();
  for (const n of model.nodes) for (const m of said(n, files).matchAll(/payload\.([A-Za-z_]\w*)/g)) if (m[1] !== RESERVED) out.add(m[1]);
  return [...out];
}

/** Add answers to instructions: before "what to change" and "how to answer", else at the end. */
export function mention(text: string, qs: Question[]): string {
  if (!qs.length) return text;
  const block = qs
    .map((q) => {
      const v = `{{payload.${q.key}}}`;
      const label = q.label.trim();
      return q.kind === "long" || q.kind === "list" ? `\n## ${label}\n<${q.key}>\n${v}\n</${q.key}>` : `${label}${/[?:]$/.test(label) ? "" : ":"} ${v}`;
    })
    .join("\n")
    .trim();
  const marks = [/^\{\{#payload\.feedback\?\}\}/m, /^#+ how to answer/im].map((r) => text.search(r)).filter((i) => i >= 0);
  if (!marks.length) return `${text.trimEnd()}\n\n${block}\n`;
  const i = Math.min(...marks);
  return `${text.slice(0, i).trimEnd()}\n\n${block}\n\n${text.slice(i)}`;
}

export function moveQuestion(qs: Question[], i: number, dir: -1 | 1): Question[] {
  const j = i + dir;
  if (j < 0 || j >= qs.length) return qs;
  const out = [...qs];
  [out[i], out[j]] = [out[j], out[i]];
  return out;
}
