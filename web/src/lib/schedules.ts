// Running pipelines on a schedule (spec 014; src/agentline/api/schedules.py). The server puts a
// schedule into words and finds the next times; here a simple choice becomes a cron expression,
// and times are shown the way this browser's locale writes them.
import { apiCall } from "../api";
import type { PreflightStatus, StartInfo } from "../types";

export type Choice =
  | { kind: "daily" | "weekdays"; time: string }
  | { kind: "weekly"; days: number[]; time: string }
  | { kind: "monthly"; day: number; time: string }
  | { kind: "hours"; every: number; time: string };

export type ChoiceKind = Choice["kind"];
export type Catchup = "latest" | "all" | "none";

export interface ScheduleEntry {
  cron: string;
  timezone: string;
  catchup: Catchup;
  enabled: boolean;
  input: Record<string, unknown> | null;
  /** "Every weekday at 8:00 AM, Chicago time"; null: no short sentence for it */
  sentence: string | null;
  /** the simple choice it equals; null: only the custom field shows it */
  choice: Choice | null;
  notes: string[];
  /** the next times (UTC); none while paused */
  next: string[];
  error: string | null;
}

export interface ScheduledRow extends ScheduleEntry {
  name: string;
  pipeline: string;
  issues: number;
  setup: PreflightStatus | null;
  /** failed_in_a_row: the latest scheduled runs that all failed */
  last_run: { id: string; status: string; created_at: number; failed_in_a_row?: number } | null;
}

export interface ScheduleDetail {
  name: string;
  pipeline: string;
  starts: string;
  /** "when GitHub sends an event": what a schedule would replace */
  starts_from: string | null;
  schedule: ScheduleEntry | null;
  start: StartInfo | null;
  setup: PreflightStatus | null;
  problem: string | null;
}

export interface SchedulePreview {
  ok: boolean;
  error: string | null;
  sentence: string | null;
  choice: Choice | null;
  notes: string[];
  next: string[];
}

export interface ScheduleBody {
  cron: string;
  timezone?: string;
  catchup?: Catchup;
  input?: Record<string, unknown> | null;
  enabled?: boolean;
  replace?: boolean;
}

/** Whether this browser writes times with AM / PM. */
export function usesHour12(locale?: string): boolean {
  return new Intl.DateTimeFormat(locale, { hour: "numeric" }).resolvedOptions().hour12 === true;
}

/** This computer's timezone, by the name the engine knows. */
export function browserZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
}

const path = (name: string) => `/schedules/${name.split("/").map(encodeURIComponent).join("/")}`;
const clock = () => `hour12=${usesHour12()}`;

export const schedulesApi = {
  list: () => apiCall<{ now: string; schedules: ScheduledRow[] }>("GET", `/schedules?${clock()}`),
  get: (name: string) => apiCall<ScheduleDetail>("GET", `${path(name)}?${clock()}`),
  preview: (cron: string, timezone: string) =>
    apiCall<SchedulePreview>("GET", `/schedules/preview?${new URLSearchParams({ cron, timezone }).toString()}&${clock()}`),
  set: (name: string, body: ScheduleBody) => apiCall<ScheduleDetail>("PUT", path(name), body),
  pause: (name: string) => apiCall<ScheduleDetail>("POST", `${path(name)}/pause`),
  resume: (name: string) => apiCall<ScheduleDetail>("POST", `${path(name)}/resume`),
  clear: (name: string) => apiCall<ScheduleDetail>("DELETE", path(name)),
};

export const SCHEDULES_CHANGED_EVENT = "agentline:schedules-changed";
export const schedulesChanged = () => window.dispatchEvent(new Event(SCHEDULES_CHANGED_EVENT));

export const KIND_LABELS: Record<ChoiceKind, string> = {
  daily: "Every day",
  weekdays: "Every weekday (Monday to Friday)",
  weekly: "On the days I pick",
  monthly: "Once a month",
  hours: "Every few hours",
};

/** Monday first, as the form lists them; the number is what the engine uses (0 = Sunday). */
export const DAYS: { n: number; short: string; name: string }[] = [
  { n: 1, short: "Mon", name: "Monday" },
  { n: 2, short: "Tue", name: "Tuesday" },
  { n: 3, short: "Wed", name: "Wednesday" },
  { n: 4, short: "Thu", name: "Thursday" },
  { n: 5, short: "Fri", name: "Friday" },
  { n: 6, short: "Sat", name: "Saturday" },
  { n: 0, short: "Sun", name: "Sunday" },
];

/** Hours that divide a day evenly, so every day looks the same. */
export const EVERY_HOURS = [1, 2, 3, 4, 6, 8, 12];

export const CATCHUP_LABELS: Record<Catchup, string> = {
  latest: "Run once when it opens again",
  all: "Run once for every time that was missed",
  none: "Skip it and wait for the next time",
};

export const DEFAULT_CHOICE: Choice = { kind: "weekdays", time: "08:00" };

/** Another kind of repeat, keeping the time. */
export function changeKind(c: Choice, kind: ChoiceKind): Choice {
  const time = c.time;
  if (c.kind === kind) return c;
  if (kind === "weekly") return { kind, days: [1], time };
  if (kind === "monthly") return { kind, day: 1, time };
  if (kind === "hours") return { kind, every: 6, time };
  return { kind, time };
}

/** The cron expression of a choice, or what is still missing. */
export function toCron(c: Choice): { cron: string } | { error: string } {
  const m = /^(\d{1,2}):(\d{2})/.exec(c.time);
  if (!m || Number(m[1]) > 23 || Number(m[2]) > 59) return { error: "Pick a time." };
  const hour = Number(m[1]);
  const min = Number(m[2]);
  switch (c.kind) {
    case "daily":
      return { cron: `${min} ${hour} * * *` };
    case "weekdays":
      return { cron: `${min} ${hour} * * 1-5` };
    case "weekly":
      if (!c.days.length) return { error: "Pick at least one day." };
      return { cron: `${min} ${hour} * * ${[...c.days].sort((a, b) => a - b).join(",")}` };
    case "monthly":
      return { cron: `${min} ${hour} ${c.day} * *` };
    case "hours": {
      if (c.every === 1) return { cron: `${min} * * * *` };
      const first = hour % c.every;
      return { cron: `${min} ${first ? `${first}-23` : "*"}/${c.every} * * *` };
    }
  }
}

const YEAR_AFTER_MS = 300 * 86_400_000;

const dayKey = (d: Date, timeZone?: string) =>
  new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" }).format(d);

/** "today, 8:00 AM", "tomorrow, 8:00 AM", "Mon, Jan 5, 8:00 AM" (with the year when it's far
 * away), in `timeZone` (default: this browser's). */
export function whenText(iso: string, opts: { now?: Date; timeZone?: string; locale?: string } = {}): string {
  const { now = new Date(), timeZone, locale } = opts;
  const d = new Date(iso);
  const time = new Intl.DateTimeFormat(locale, { timeZone, hour: "numeric", minute: "2-digit" }).format(d);
  const day = dayKey(d, timeZone);
  const today = dayKey(now, timeZone);
  // the calendar day after today's (noon UTC: no clock change can move it to another day)
  const next = new Date(new Date(`${today}T12:00:00Z`).getTime() + 86_400_000).toISOString().slice(0, 10);
  if (day === today) return `today, ${time}`;
  if (day === next) return `tomorrow, ${time}`;
  const date = new Intl.DateTimeFormat(locale, {
    timeZone,
    weekday: "short",
    month: "short",
    day: "numeric",
    ...(d.getTime() - now.getTime() < YEAR_AFTER_MS ? {} : { year: "numeric" }),
  }).format(d);
  return `${date}, ${time}`;
}

export const capitalize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** Whether two zones show the same clock at that moment (Chicago and Menominee do). */
export function sameClock(iso: string, a: string, b: string): boolean {
  const f = (timeZone: string) =>
    new Intl.DateTimeFormat("en-CA", { timeZone, dateStyle: "short", timeStyle: "short" }).format(new Date(iso));
  try {
    return f(a) === f(b);
  } catch {
    return a === b;
  }
}

/** The dialog's lines for the next times: in the schedule's own timezone, plus yours when it
 * differs. */
export function nextLines(next: string[], zone: string, opts: { now?: Date; here?: string; locale?: string } = {}): string[] {
  const here = opts.here ?? browserZone();
  return next.map((iso) => {
    const there = capitalize(whenText(iso, { ...opts, timeZone: zone }));
    if (sameClock(iso, zone, here)) return there;
    // the same day in both: its name once is enough
    const [day, mine] = [zone, here].map((timeZone) => whenText(iso, { ...opts, timeZone }));
    const cut = mine.lastIndexOf(", ");
    const short = day.startsWith(mine.slice(0, cut + 2)) ? mine.slice(cut + 2) : mine;
    return `${there} (${short} your time)`;
  });
}

/** What a schedule is called where there is no room or no sentence for it. */
export const sentenceOf = (s: Pick<ScheduleEntry, "sentence" | "error">): string =>
  s.sentence ?? (s.error ? "This schedule has a mistake" : "On a custom schedule");

/** Why a scheduled pipeline can't run now, in a few words; null: it can. */
export function blockedText(r: Pick<ScheduledRow, "issues" | "error" | "setup">): string | null {
  if (r.issues > 0 || r.error) return "Has something to fix";
  return r.setup?.status === "needs_setup" ? "Needs setup" : null;
}

/** "The last 12 runs failed": a schedule that goes on failing, else null. */
export function failingText(r: ScheduledRow): string | null {
  const n = r.last_run?.failed_in_a_row ?? 0;
  return r.enabled && n > 1 ? `The last ${n} runs failed` : null;
}

/** The pipeline card's line. */
export function cardLine(r: ScheduledRow | undefined, now?: Date): string {
  if (!r) return "Run on a schedule";
  if (!r.enabled) return "Schedule paused";
  if (blockedText(r)) return "Scheduled, but it can't run yet";
  const failing = failingText(r);
  if (failing) return failing;
  return r.next.length ? `Next: ${whenText(r.next[0], { now })}` : sentenceOf(r);
}

/** The timezones to pick from, always with the ones in use. */
export function zoneOptions(...inUse: string[]): string[] {
  const all: string[] =
    typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [];
  return [...new Set(["UTC", ...all, ...inUse.filter(Boolean)])].sort();
}

export const zoneLabel = (z: string) => z.replace(/_/g, " ");
