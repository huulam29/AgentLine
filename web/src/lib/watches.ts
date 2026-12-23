// Pipelines that start for each new file in a folder (spec 025; src/agentline/api/folders.py).
import { apiCall } from "../api";
import type { PreflightStatus, StartInfo } from "../types";

export interface WatchEntry {
  folder: string;
  /** the start field that gets the file's text; null: the first large text field */
  into: string | null;
  input: Record<string, unknown> | null;
  enabled: boolean;
  /** why nothing starts now, as a sentence */
  stopped: string | null;
  /** files that couldn't be read, newest first */
  problems: { name: string; why: string; at: number }[];
  last_run: { id: string; status: string; created_at: number } | null;
}

export interface WatchRow extends WatchEntry {
  name: string;
  pipeline: string;
  issues: number;
  setup: PreflightStatus | null;
}

export interface WatchDetail {
  name: string;
  pipeline: string;
  /** "when GitHub sends an event": what a folder would replace */
  starts_from: string | null;
  watch: WatchEntry | null;
  start: StartInfo | null;
  /** the start fields that can take a file's text, the likeliest first */
  fields: string[];
  setup: PreflightStatus | null;
  problem: string | null;
}

export interface WatchBody {
  folder: string;
  into?: string | null;
  input?: Record<string, unknown> | null;
  replace?: boolean;
}

const path = (name: string) => `/watches/${name.split("/").map(encodeURIComponent).join("/")}`;

export const watchesApi = {
  list: () => apiCall<{ watches: WatchRow[] }>("GET", "/watches"),
  get: (name: string) => apiCall<WatchDetail>("GET", path(name)),
  set: (name: string, body: WatchBody) => apiCall<WatchDetail>("PUT", path(name), body),
  pause: (name: string) => apiCall<WatchDetail>("POST", `${path(name)}/pause`),
  resume: (name: string) => apiCall<WatchDetail>("POST", `${path(name)}/resume`),
  clear: (name: string) => apiCall<WatchDetail>("DELETE", path(name)),
};

/** "Offers" for "~/Documents/Offers/". */
export function folderName(folder: string): string {
  return folder.replace(/[\\/]+$/, "").split(/[\\/]/).pop() || folder;
}

/** Why a watched pipeline can't start now, or null. */
export function watchBlocked(w: Pick<WatchRow, "issues" | "setup" | "stopped" | "enabled">): string | null {
  if (!w.enabled) return null;
  if (w.issues) return "Something in the pipeline needs fixing";
  if (w.setup?.status === "needs_setup") return "Needs setup";
  return w.stopped;
}

/** The line on a pipeline's card. */
export function watchLine(w: WatchRow): string {
  if (!w.enabled) return `Folder ${folderName(w.folder)} paused`;
  return watchBlocked(w) ? `Watches ${folderName(w.folder)}, but it can't run now` : `Starts for new files in ${folderName(w.folder)}`;
}
