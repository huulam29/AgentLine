// "Output fields" without JSON Schema (spec 018): a list of named answers, each with a kind. A
// schema that says more than this list can is left to the JSON box.

export type AnswerKind = "text" | "number" | "yesno" | "choice" | "list";

export interface AnswerField {
  name: string;
  kind: AnswerKind;
  /** what to write there, for the AI */
  help: string;
  /** "choice": the allowed answers */
  options: string[];
  required: boolean;
}

type Json = Record<string, unknown>;
const isObj = (v: unknown): v is Json => !!v && typeof v === "object" && !Array.isArray(v);
const only = (o: Json, keys: string[]) => Object.keys(o).every((k) => keys.includes(k));

export const KINDS: { kind: AnswerKind; label: string }[] = [
  { kind: "text", label: "Text" },
  { kind: "list", label: "List" },
  { kind: "choice", label: "One of…" },
  { kind: "yesno", label: "Yes or no" },
  { kind: "number", label: "Number" },
];

function readField(name: string, s: unknown, required: boolean): AnswerField | null {
  if (!isObj(s) || !only(s, ["type", "description", "enum", "items"])) return null;
  if (s.description !== undefined && typeof s.description !== "string") return null;
  const f = { name, help: s.description ?? "", options: [] as string[], required };
  if (s.enum !== undefined) {
    if (!Array.isArray(s.enum) || s.items || !s.enum.every((x) => typeof x === "string") || (s.type ?? "string") !== "string") return null;
    return { ...f, kind: "choice", options: s.enum as string[] };
  }
  if (s.type === "array") {
    const it = s.items;
    return isObj(it) && only(it, ["type"]) && it.type === "string" ? { ...f, kind: "list" } : null;
  }
  if (s.items !== undefined) return null;
  const kind = ({ string: "text", number: "number", boolean: "yesno" } as Record<string, AnswerKind>)[String(s.type)];
  return kind ? { ...f, kind } : null;
}

/** The list a schema is equal to; null when the list can't show all of it. */
export function readFields(schema: unknown): AnswerField[] | null {
  if (!isObj(schema) || !only(schema, ["type", "properties", "required"]) || schema.type !== "object") return null;
  const required = schema.required ?? [];
  if (!Array.isArray(required) || !isObj(schema.properties ?? {})) return null;
  const props = (schema.properties ?? {}) as Json;
  if (required.some((r) => !(String(r) in props))) return null;
  const out = Object.entries(props).map(([k, v]) => readField(k, v, required.includes(k)));
  return out.every((f) => f !== null) ? out : null;
}

const SCHEMA: Record<AnswerKind, Json> = {
  text: { type: "string" },
  number: { type: "number" },
  yesno: { type: "boolean" },
  choice: { type: "string" },
  list: { type: "array", items: { type: "string" } },
};

export function toSchema(fields: AnswerField[]): Json {
  const properties: Json = {};
  for (const f of fields)
    properties[f.name] = {
      ...SCHEMA[f.kind],
      ...(f.kind === "choice" ? { enum: f.options } : {}),
      ...(f.help ? { description: f.help } : {}),
    };
  const required = fields.filter((f) => f.required).map((f) => f.name);
  return { type: "object", ...(required.length ? { required } : {}), properties };
}

/** A typed name as a field name later steps can use: "Key points" -> "key_points". */
export function fieldName(typed: string): string {
  const s = typed.trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  return /^\d/.test(s) ? `f_${s}` : s;
}

/** The name for a new field that isn't taken yet. */
export function freeName(base: string, fields: AnswerField[]): string {
  const taken = new Set(fields.map((f) => f.name));
  if (!taken.has(base)) return base;
  for (let i = 2; ; i++) if (!taken.has(`${base}_${i}`)) return `${base}_${i}`;
}
