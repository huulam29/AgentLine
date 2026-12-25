// The "Needs setup" Fix forms (components/Preflight.tsx), pure parts for tests: which values to
// save, whether they look right before saving, and what to say after checking again.
import type { PreflightStatus, SetupAction, SetupField } from "../types";

/** The values to save: typed, trimmed, non-empty. */
export function valuesToSave(fields: SetupField[], values: Record<string, string>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const f of fields) {
    const v = (values[f.name] ?? "").trim();
    if (v) out[f.name] = v;
  }
  return out;
}

const looksLikeAddress = (f: SetupField) => /_URL$/.test(f.name) || (f.placeholder ?? "").startsWith("http");

/** A plain problem per field that would fail anyway (what, then how), or none. */
export function fieldProblems(fields: SetupField[], values: Record<string, string>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const f of fields) {
    const v = (values[f.name] ?? "").trim();
    if (!v) continue;
    if (looksLikeAddress(f) && !/^https?:\/\/\S+$/.test(v)) out[f.name] = `Start the address with https://, like ${f.placeholder ?? "https://example.com"}.`;
    else if (/EMAIL$|^SMTP_USER$/.test(f.name) && !/^\S+@\S+\.\S+$/.test(v)) out[f.name] = "Enter the whole email address, like you@example.com.";
  }
  return out;
}

/** Whether Save can run: every asked-for field typed and nothing wrong with them. */
export function canSave(fields: SetupField[], values: Record<string, string>): boolean {
  const typed = valuesToSave(fields, values);
  return fields.every((f) => f.name in typed) && Object.keys(fieldProblems(fields, values)).length === 0;
}

/** What the list says after checking again. */
export function recheckSummary(status: PreflightStatus | null): string {
  if (!status) return "Couldn't check again. Reload the page to see the current setup.";
  const n = status.issues.length;
  if (status.status === "ready" || n === 0) return "Ready. This pipeline can run on this computer now.";
  return `${n} thing${n === 1 ? "" : "s"} still to set up.`;
}

/** The Settings tab a `settings` fix opens, as a link. */
export function settingsHref(tab: string): string {
  return `#/settings?tab=${encodeURIComponent(tab)}`;
}

/** The Settings tab named in the address (`#/settings?tab=mcp`), if any. */
export function tabFromHash(hash: string): string | null {
  const q = hash.split("?")[1];
  if (!q) return null;
  return new URLSearchParams(q).get("tab");
}

/** The Fix button's words for each kind of fix (the button opens the inline steps). */
export function fixButtonLabel(a: SetupAction | null | undefined): string {
  if (!a) return "How to fix";
  switch (a.kind) {
    case "secret":
      return a.title;
    case "ai_tool":
      return `Add ${a.label}`;
    case "sign_in":
      return `Sign in to ${a.label}`;
    case "install":
      return `Install ${a.label}`;
    case "settings":
      return a.label;
    case "editor":
    case "connect":
      return a.label;
    case "check":
      return "Check again";
  }
}

/** What an `editor` fix asks for: which step, and which of its values when the engine named one. */
export function editorFixText(a: { node: string | null; field?: string }): string {
  if (!a.node) return "Change the pipeline's defaults in the inspector.";
  return a.field
    ? `Select the step "${a.node}" and change ${a.field} in the inspector, then check again.`
    : `Select the step "${a.node}" and change it in the inspector.`;
}

/** The Save button after a connection test (phase 72): a failed test turns Save into
 * "Save anyway" with a warning, so nothing that didn't connect is saved by accident. */
export function saveAfterTest(test: "ok" | "failed" | null): { label: string; warning: string | null } {
  if (test === "failed") return { label: "Save anyway", warning: "The connection test failed. Save anyway?" };
  return { label: "Save", warning: null };
}
