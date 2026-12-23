// Undo and redo in the editor (phase 92): snapshots of the pipeline and of the instruction files.
import type { Model } from "../types";
import { clone } from "./graph";

export interface Snap {
  model: Model;
  /** text by file path */
  files: Record<string, string>;
}

export interface Trail {
  past: Snap[];
  now: Snap | null;
  future: Snap[];
  /** when the last change came, to take fast typing in one place as one change */
  at: number;
}

export const EMPTY: Trail = { past: [], now: null, future: [], at: 0 };
const MAX = 100;
const MERGE_MS = 1000;

const content = (m: Model) => {
  const { issues: _i, setup: _s, ...rest } = m;
  void _i;
  void _s;
  return JSON.stringify(rest);
};
export const sameModel = (a: Model, b: Model): boolean => a === b || content(a) === content(b);

/** A file first read isn't a change; one whose text differs is. */
const filesChanged = (a: Record<string, string>, b: Record<string, string>) => Object.keys(b).filter((p) => p in a && a[p] !== b[p]);
const filesNew = (a: Record<string, string>, b: Record<string, string>) => Object.keys(b).some((p) => !(p in a));

/** Record what the editor shows now. The same trail comes back when nothing changed. */
export function record(t: Trail, snap: Snap, time: number): Trail {
  if (!t.now) return { ...EMPTY, now: snap };
  const model = !sameModel(t.now.model, snap.model);
  const files = filesChanged(t.now.files, snap.files);
  if (!model && !files.length) {
    // just read from disk, or issues that changed: the older snapshots learn the file's text too
    if (!filesNew(t.now.files, snap.files)) return t.now.model === snap.model ? t : { ...t, now: snap };
    const known = (s: Snap): Snap => ({ ...s, files: { ...snap.files, ...s.files } });
    return { ...t, past: t.past.map(known), now: known({ ...t.now, model: snap.model }), future: t.future.map(known) };
  }
  if (!model && files.length === 1 && t.past.length && time - t.at < MERGE_MS) return { past: t.past, now: snap, future: [], at: time };
  return { past: [...t.past, t.now].slice(-MAX), now: snap, future: [], at: model ? 0 : time };
}

export function undo(t: Trail): Trail {
  const to = t.past.at(-1);
  return to && t.now ? { past: t.past.slice(0, -1), now: to, future: [t.now, ...t.future], at: 0 } : t;
}

export function redo(t: Trail): Trail {
  const to = t.future[0];
  return to && t.now ? { past: [...t.past, t.now], now: to, future: t.future.slice(1), at: 0 } : t;
}

/** After a save the server knows new positions in the file: an older snapshot takes them for the
 * links and steps it still has, so writing it back keeps the file's comments. */
export function rebase(model: Model, saved: Model): Model {
  const m = clone(model);
  const free = saved.edges.map((e) => ({ ...e }));
  for (const e of m.edges) {
    delete e.chain_index;
    const i = free.findIndex((s) => s.src === e.src && s.dst === e.dst && (s.when ?? null) === (e.when ?? null));
    if (i < 0) continue;
    const [s] = free.splice(i, 1);
    if (s.chain_index !== undefined) e.chain_index = s.chain_index;
  }
  const ids = new Set(saved.nodes.map((n) => n.id));
  for (const n of m.nodes) if (n.prev_id && (!ids.has(n.prev_id) || ids.has(n.id))) delete n.prev_id;
  return m;
}
