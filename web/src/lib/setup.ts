// First-run setup (api/setup.py), pure helpers for components/SetupDialog.tsx. Since phase 66 it
// is one step, "Connect an AI provider" (keys, a Claude login, a local server); the AI tool
// (harness) the Chat uses is picked silently: the built-in one when it can run, and it stays
// changeable in Settings > AI tools.

import type { SetupHarness, SetupStatus } from "../types";

export type SetupStep = "connect" | "done";

/** At least one provider is connected and works. */
export function connected(s: SetupStatus): boolean {
  return s.sources.some((x) => x.available);
}

/** The model choices for a harness: its models, plus "its own default" for a CLI harness that
 * doesn't need one (Claude Code picks its own model). */
export function harnessModelOptions(h: SetupHarness): { value: string; label: string }[] {
  const opts = h.models.map((m) => ({ value: m, label: m }));
  return h.cli ? [{ value: "", label: `${h.title}'s own default` }, ...opts] : opts;
}

/** The AI tool picked without asking: the saved one while it can run, else the built-in harness
 * when it has a model, else the first that can run (Claude Code for a Claude subscription,
 * whose models the built-in harness can't call). Null when none can run yet. */
export function defaultChoice(s: SetupStatus): { harness: SetupHarness; model: string } | null {
  const can = (h: SetupHarness) => h.available && (h.cli !== null || h.models.length > 0);
  const saved = s.choice ? s.harnesses.find((h) => h.id === s.choice?.harness && can(h)) : undefined;
  if (saved) return { harness: saved, model: s.choice?.model ?? "" };
  const h = s.harnesses.find((x) => x.id === "builtin" && can(x)) ?? s.harnesses.find(can);
  if (!h) return null;
  const model = h.model && h.models.includes(h.model) ? h.model : (harnessModelOptions(h)[0]?.value ?? "");
  return { harness: h, model };
}

/** A choice still has to be saved (nothing saved yet, or the saved one can't run). */
export function needsChoice(s: SetupStatus): boolean {
  const d = defaultChoice(s);
  return !!d && (s.choice?.harness !== d.harness.id || s.needs_setup);
}

/** Ask for the setup popup from anywhere (Settings > General: "Run setup again"). */
export const OPEN_SETUP_EVENT = "agentline:open-setup";

/** Ask for it from something that waits for a provider (Start a run): the popup closes as soon as
 * one works, without its "You're connected" page, and SETTINGS_CHANGED_EVENT follows. */
export function openSetupAndReturn(): void {
  window.dispatchEvent(new CustomEvent(OPEN_SETUP_EVENT, { detail: { returning: true } }));
}
