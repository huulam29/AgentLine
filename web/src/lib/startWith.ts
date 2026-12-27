// What the next Start a run window opens with (phase 125): an earlier run's answers ("Run again"),
// or a result to go on with ("Use in another pipeline"). Kept in memory only: it can hold a whole
// document, which has no place in the browser's storage.
import type { StartInfo } from "../types";
import { startForm, valuesFrom, type FormField, type FormValues } from "./startForm";

export interface Seed {
  /** the run it comes from, as the person knows it */
  from: string;
  /** opens on this pipeline; absent: the person picks one */
  pipeline?: string;
  /** the answers of that run */
  payload?: Record<string, unknown>;
  /** a result, for the box that takes the most text */
  text?: string;
  /** the text holds this many results (a whole list) */
  results?: number;
  /** the text is these files' (`from` names them); `payload` has the other answers */
  files?: boolean;
}

/** Set by "Ask for changes" and "Try again" (agentline.tryagain.OWN_FIELDS), never by a person. */
const OWN_FIELDS = ["feedback", "last_result"];

let next: Seed | null = null;

/** Start a run opens over the page the person is on, so Cancel leaves them there. */
export const START_WITH = "agentline:start-with";

export function startWith(seed: Seed): void {
  next = seed;
  window.dispatchEvent(new Event(START_WITH));
}

export function takeSeed(): Seed | null {
  const s = next;
  next = null;
  return s;
}

/** A run's input as answers for the form, or null when it isn't a set of named fields. */
export function answersOf(payload: unknown): Record<string, unknown> | null {
  if (typeof payload !== "object" || payload === null || Array.isArray(payload)) return null;
  return Object.fromEntries(Object.entries(payload).filter(([k]) => !OWN_FIELDS.includes(k)));
}

/** The box a whole text belongs in: the first long one, required before optional, else a short one. */
export function boxFor(fields: FormField[]): FormField | null {
  for (const kind of ["long", "text"] as const) {
    const those = fields.filter((f) => f.kind === kind);
    const best = those.find((f) => f.required) ?? those[0];
    if (best) return best;
  }
  return null;
}

export interface Seeded {
  values: FormValues;
  base: Record<string, unknown>;
  /** the first message, for a pipeline that starts with a chat */
  message: string;
  /** one line that says what was filled in; `ok: false` when nothing could be */
  note: string;
  ok: boolean;
}

/** The form of `info` with the seed filled in. */
export function seeded(info: StartInfo, seed: Seed): Seeded {
  const f = startForm(info);
  if (seed.payload && !seed.files) {
    const base = { ...f.base, ...seed.payload };
    const text = seed.payload.text;
    return {
      values: valuesFrom(f.fields, base),
      base: info.input === "json" ? base : f.base,
      message: typeof text === "string" ? text : "",
      note: `These are the answers from "${seed.from}". Change what you like.`,
      ok: true,
    };
  }
  const text = seed.text ?? "";
  const base = { ...f.base, ...seed.payload };
  const values = seed.payload ? valuesFrom(f.fields, base) : f.values;
  const what = seed.files ? `The text of ${seed.from} is` : seed.results === undefined ? `The result of "${seed.from}" is` : `${seed.results} ${seed.results === 1 ? "result" : "results"} of "${seed.from}" ${seed.results === 1 ? "is" : "are"}`;
  if (info.input === "chat") {
    return { values, base, message: text, note: `${what} your message.`, ok: true };
  }
  const box = boxFor(f.fields);
  if (!box) {
    return { values, base, message: "", note: "This pipeline has no box for a text. Pick another one.", ok: false };
  }
  return {
    values: { ...values, [box.key]: text },
    base: info.input === "json" ? base : f.base,
    message: "",
    note: `${what} in "${box.label}".`,
    ok: true,
  };
}
