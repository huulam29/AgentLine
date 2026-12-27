// Background AI (phase 65; agentline/jobs.py, api/jobs.py): the queue of automatic triage,
// reviews, probes, advisor calls and run chat replies, with a daily budget and two switches.
import { apiCall } from "../api";

export type JobStatus = "queued" | "running" | "done" | "failed" | "cancelled" | "skipped";

export interface BackgroundJob {
  id: string;
  kind: string;
  subject: string;
  status: JobStatus;
  interactive: boolean;
  attempts: number;
  cost_usd: number;
  error: string | null;
  reason: string | null;
  created_at: number;
  started_at: number | null;
  finished_at: number | null;
}

export interface BackgroundSettings {
  daily_budget_usd: number;
  triage: boolean;
  reviews: boolean;
  concurrency: number;
  job_timeout_s: number;
  spent_today_usd: number;
  env_off: { triage: boolean; reviews: boolean; advisor: boolean };
}

export type BackgroundChange = Partial<Pick<BackgroundSettings, "daily_budget_usd" | "triage" | "reviews">>;

export const jobsApi = {
  list: (limit = 30) => apiCall<{ jobs: BackgroundJob[]; background: BackgroundSettings }>("GET", `/jobs?limit=${limit}`),
  cancel: (id: string) => apiCall<{ job: BackgroundJob }>("POST", `/jobs/${encodeURIComponent(id)}/cancel`),
  settings: () => apiCall<BackgroundSettings>("GET", "/background"),
  save: (body: BackgroundChange) => apiCall<BackgroundSettings>("PUT", "/background", body),
};

const KIND_LABEL: Record<string, string> = {
  triage: "Finding the cause of a failure",
  review: "Run review",
  probe: "Probe",
  advisor: "Effect advisor",
  runchat: "Run chat reply",
  trystep: "Step tried in the editor",
  picture: "Text read from a picture",
};

export function jobLabel(j: Pick<BackgroundJob, "kind">): string {
  return KIND_LABEL[j.kind] ?? j.kind;
}

/** The <Status> tone and word for a job. */
export function jobStatus(j: Pick<BackgroundJob, "status">): { s: string; word: string } {
  const words: Record<JobStatus, string> = {
    queued: "Waiting",
    running: "Running",
    done: "Done",
    failed: "Failed",
    cancelled: "Cancelled",
    skipped: "Skipped",
  };
  const tone: Record<JobStatus, string> = {
    queued: "pending",
    running: "running",
    done: "done",
    failed: "failed",
    cancelled: "cancelled",
    skipped: "skipped",
  };
  return { s: tone[j.status] ?? "pending", word: words[j.status] ?? j.status };
}

export function canCancel(j: Pick<BackgroundJob, "status">): boolean {
  return j.status === "queued" || j.status === "running";
}

/** "$0.12 of $1.00 today" (and "off" for a zero budget). */
export function budgetLine(b: Pick<BackgroundSettings, "daily_budget_usd" | "spent_today_usd">): string {
  if (b.daily_budget_usd <= 0) return "Paid background AI is off (budget $0).";
  return `$${b.spent_today_usd.toFixed(2)} of $${b.daily_budget_usd.toFixed(2)} spent today (resets at midnight UTC).`;
}
