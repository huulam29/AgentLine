// A step's instructions kept in a file next to the pipeline (spec 018): the editor holds their
// text, unsaved edits included, and saves it with the pipeline.
import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { api } from "../api";

export interface StepTextFile {
  /** as last read; null: there is no such file yet */
  base: string | null;
  text: string;
  error?: string;
}

export interface StepTexts {
  files: Record<string, StepTextFile>;
  load: (path: string) => void;
  set: (path: string, text: string) => void;
  /** the first of prompts/x.md, prompts/x-2.md, … that doesn't exist */
  free: (id: string) => Promise<string>;
}

export const StepTextContext = createContext<StepTexts | null>(null);
export const useStepTexts = (): StepTexts | null => useContext(StepTextContext);

/** Files whose text was edited: what a save sends, and what it was edited from. */
export function editedFiles(files: Record<string, StepTextFile>): { files: Record<string, string>; base: Record<string, string | null> } {
  const out = { files: {} as Record<string, string>, base: {} as Record<string, string | null> };
  for (const [path, f] of Object.entries(files)) {
    if (f.error || f.text === (f.base ?? "")) continue;
    out.files[path] = f.text;
    out.base[path] = f.base;
  }
  return out;
}

export function useStepTextStore(pipeline: string): StepTexts & { reset: () => void; saved: () => void } {
  const [files, setFiles] = useState<Record<string, StepTextFile>>({});
  const load = useCallback(
    (path: string) => {
      api
        .stepText(pipeline, path)
        .then((r) => setFiles((fs) => (fs[path] ? fs : { ...fs, [path]: { base: r.text, text: r.text ?? "" } })))
        .catch((e: Error) => setFiles((fs) => (fs[path] ? fs : { ...fs, [path]: { base: null, text: "", error: e.message } })));
    },
    [pipeline],
  );
  const set = useCallback((path: string, text: string) => setFiles((fs) => ({ ...fs, [path]: { base: fs[path]?.base ?? null, text } })), []);
  const free = useCallback(
    async (id: string) => {
      for (let i = 1; i < 50; i++) {
        const path = `prompts/${id}${i > 1 ? `-${i}` : ""}.md`;
        if ((await api.stepText(pipeline, path)).text === null) return path;
      }
      throw new Error("Couldn't find a free file name.");
    },
    [pipeline],
  );
  const reset = useCallback(() => setFiles({}), []);
  const saved = useCallback(
    () => setFiles((fs) => Object.fromEntries(Object.entries(fs).map(([p, f]) => [p, f.error ? f : { base: f.text, text: f.text }]))),
    [],
  );
  return useMemo(() => ({ files, load, set, free, reset, saved }), [files, load, set, free, reset, saved]);
}
