// Run numbers shared by the run list and the run view ("<pipeline> #<n>", lib/words.ts).
// The list refreshes them on every poll; the run view asks once when it doesn't know its run.
import { useEffect, useSyncExternalStore } from "react";
import { api } from "../api";
import type { Run } from "../types";
import { runNumbers } from "./words";

/** How many runs are counted: numbers stay right while a pipeline has fewer runs than this. */
export const COUNTED_RUNS = 500;

let numbers = new Map<string, number>();
const listeners = new Set<() => void>();
let asking: Promise<void> | null = null;

export function setRunNumbers(runs: Run[]): void {
  numbers = runNumbers(runs);
  listeners.forEach((f) => f());
}

/** A run's number when the list has counted it already. */
export function runNumberOf(id: string): number | undefined {
  return numbers.get(id);
}

function subscribe(f: () => void): () => void {
  listeners.add(f);
  return () => listeners.delete(f);
}

/** All runs (newest first, up to COUNTED_RUNS), numbering them on the way. */
export async function loadAllRuns(): Promise<Run[]> {
  const r = await api.runs("", COUNTED_RUNS);
  setRunNumbers(r.runs);
  return r.runs;
}

export function useRunNumber(id: string): number | undefined {
  const n = useSyncExternalStore(subscribe, () => numbers.get(id));
  useEffect(() => {
    if (numbers.has(id) || asking) return;
    asking = loadAllRuns()
      .then(() => undefined)
      .catch(() => undefined)
      .finally(() => {
        asking = null;
      });
  }, [id]);
  return n;
}
