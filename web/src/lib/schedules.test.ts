import { describe, expect, it } from "vitest";
import {
  blockedText,
  cardLine,
  changeKind,
  failingText,
  nextLines,
  toCron,
  usesHour12,
  whenText,
  zoneOptions,
  type Choice,
  type ScheduledRow,
} from "./schedules";

const cron = (c: Choice) => {
  const r = toCron(c);
  return "cron" in r ? r.cron : r.error;
};
// Intl puts a narrow no-break space before AM / PM
const plain = (s: string) => s.replace(/\u202f/g, " ");

describe("a choice as cron", () => {
  it.each<[Choice, string]>([
    [{ kind: "daily", time: "08:05" }, "5 8 * * *"],
    [{ kind: "weekdays", time: "17:30" }, "30 17 * * 1-5"],
    [{ kind: "weekly", days: [4, 0, 1], time: "00:00" }, "0 0 * * 0,1,4"],
    [{ kind: "monthly", day: 31, time: "09:00" }, "0 9 31 * *"],
    [{ kind: "hours", every: 1, time: "08:15" }, "15 * * * *"],
    [{ kind: "hours", every: 2, time: "08:00" }, "0 */2 * * *"],
    [{ kind: "hours", every: 6, time: "08:30" }, "30 2-23/6 * * *"],
    [{ kind: "weekly", days: [], time: "08:00" }, "Pick at least one day."],
    [{ kind: "daily", time: "" }, "Pick a time."],
  ])("%j", (c, want) => expect(cron(c)).toBe(want));

  it("keeps the time when the kind changes", () => {
    expect(changeKind({ kind: "daily", time: "07:10" }, "monthly")).toEqual({ kind: "monthly", day: 1, time: "07:10" });
    const weekly: Choice = { kind: "weekly", days: [2, 3], time: "07:10" };
    expect(changeKind(weekly, "weekly")).toBe(weekly);
  });
});

describe("times", () => {
  const now = new Date("2026-12-23T18:00:00Z"); // noon in Chicago
  const at = (iso: string, timeZone = "America/Chicago", locale = "en-US") =>
    plain(whenText(iso, { now, timeZone, locale }));

  it("says today and tomorrow by the calendar of the timezone", () => {
    expect(at("2026-12-23T23:00:00Z")).toBe("today, 5:00 PM");
    expect(at("2026-12-24T14:00:00Z")).toBe("tomorrow, 8:00 AM");
    expect(at("2026-12-24T03:00:00Z")).toBe("today, 9:00 PM");
    expect(at("2026-12-24T03:00:00Z", "UTC")).toBe("tomorrow, 3:00 AM");
    expect(at("2026-12-28T14:00:00Z")).toBe("Mon, Dec 28, 8:00 AM");
    expect(at("2027-01-05T14:00:00Z")).toBe("Tue, Jan 5, 8:00 AM");
    expect(at("2027-12-01T14:00:00Z")).toBe("Wed, Dec 1, 2027, 8:00 AM");
  });

  it("knows tomorrow on the night the clocks change", () => {
    const before = new Date("2026-11-01T05:30:00Z"); // Nov 1, 00:30 in Chicago; a 25 h day
    expect(plain(whenText("2026-11-02T05:30:00Z", { now: before, timeZone: "America/Chicago", locale: "en-US" }))).toBe(
      "today, 11:30 PM",
    );
  });

  it("writes 12 or 24 hours like the locale", () => {
    expect(at("2026-12-23T23:00:00Z", "America/Chicago", "de-DE")).toBe("today, 17:00");
    expect(usesHour12("en-US")).toBe(true);
    expect(usesHour12("de-DE")).toBe(false);
  });

  it("adds your time only when the clocks differ", () => {
    const line = (zone: string) =>
      nextLines(["2026-12-24T14:00:00Z"], zone, { now, here: "America/Chicago", locale: "en-US" }).map(plain);
    expect(line("America/Menominee")).toEqual(["Tomorrow, 8:00 AM"]);
    expect(line("Europe/Berlin")).toEqual(["Tomorrow, 3:00 PM (8:00 AM your time)"]);
    expect(line("Asia/Tokyo")).toEqual(["Today, 11:00 PM (tomorrow, 8:00 AM your time)"]);
    expect(nextLines(["2026-12-24T03:00:00Z"], "UTC", { now, here: "America/Chicago", locale: "en-US" }).map(plain)).toEqual([
      "Tomorrow, 3:00 AM (today, 9:00 PM your time)",
    ]);
  });
});

describe("a scheduled pipeline in a few words", () => {
  const row = (over: Partial<ScheduledRow>) =>
    ({ enabled: true, next: ["2026-12-24T14:00:00Z"], issues: 0, error: null, setup: null, sentence: "Every day", ...over }) as ScheduledRow;

  it("the card's line", () => {
    expect(cardLine(undefined)).toBe("Run on a schedule");
    expect(cardLine(row({ enabled: false }))).toBe("Schedule paused");
    expect(cardLine(row({ setup: { status: "needs_setup", issues: [] } }))).toBe("Scheduled, but it can't run yet");
    expect(cardLine(row({}), new Date("2026-12-24T13:00:00Z"))).toMatch(/^Next: /);
  });

  it("says when it goes on failing", () => {
    const last_run = { id: "r1", status: "dead", created_at: 1, failed_in_a_row: 12 };
    expect(cardLine(row({ last_run }))).toBe("The last 12 runs failed");
    expect(failingText(row({ last_run: { ...last_run, failed_in_a_row: 1 } }))).toBeNull();
    expect(failingText(row({ last_run, enabled: false }))).toBeNull();
  });

  it("says why it can't run", () => {
    expect(blockedText(row({}))).toBeNull();
    expect(blockedText(row({ issues: 2 }))).toBe("Has something to fix");
    expect(blockedText(row({ setup: { status: "needs_setup", issues: [] } }))).toBe("Needs setup");
  });

  it("offers the timezone in use even when the browser doesn't list it", () => {
    expect(zoneOptions("Old/Name")).toContain("Old/Name");
    expect(zoneOptions("UTC").filter((z) => z === "UTC")).toHaveLength(1);
  });
});
