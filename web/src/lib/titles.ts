// The names people see (phase 92): a pipeline or step can have a `title:` in any language. The
// pipeline list brings them, so every page that names a pipeline or a step reads them from here.
import type { ModelNode, PipelineSummary } from "../types";
import { templateTitle } from "./templates";
import { fieldLabel } from "./words";

const titles = new Map<string, string>();
const steps = new Map<string, Record<string, string>>();

/** Call before the pipeline list is shown: pages read the titles while they draw. */
export function rememberTitles(list: PipelineSummary[]): void {
  titles.clear();
  steps.clear();
  for (const p of list)
    for (const key of [p.name, p.pipeline]) {
      if (!key) continue;
      if (p.title) titles.set(key, p.title);
      if (p.step_titles) steps.set(key, p.step_titles);
    }
}

/** "weekly-update" -> its title, else "Weekly update". */
export function pipelineTitle(name: string | null | undefined): string {
  return name ? (titles.get(name) ?? templateTitle(name)) : "A pipeline";
}

/** A step by its id, where the pipeline itself isn't at hand. */
export function stepTitle(pipeline: string | null | undefined, id: string): string {
  return (pipeline && steps.get(pipeline)?.[id]) || fieldLabel(id);
}

/** A step of a pipeline that is at hand (its unsaved title too). */
export function nodeTitle(n: ModelNode): string {
  const t = n.fields.title;
  return typeof t === "string" && t.trim() ? t : fieldLabel(n.id);
}
