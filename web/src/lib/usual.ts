// What a run usually takes, in round words (phase 126): "about 40 seconds and $0.02".
import type { Usual } from "../types";
import { formatCost } from "./runs";

/** Seconds as people say them. */
export function aboutTime(seconds: number): string {
  if (seconds < 8) return "a few seconds";
  if (seconds < 55) return `about ${Math.round(seconds / 10) * 10 || 10} seconds`;
  if (seconds < 90) return "about a minute";
  const min = Math.round(seconds / 60);
  if (min < 55) return `about ${min < 10 ? min : Math.round(min / 5) * 5} minutes`;
  if (min < 90) return "about an hour";
  return `about ${Math.round(min / 60)} hours`;
}

export function aboutCost(usd: number): string {
  return usd < 0.01 ? "less than a cent" : `about ${formatCost(usd)}`;
}

/** The line under the Start button. No cost: the provider didn't say, or it's a subscription. */
export function usualLine(u: Usual | null | undefined): string {
  if (!u) return "";
  return `Usually takes ${aboutTime(u.seconds)}${u.usd > 0 ? ` and costs ${aboutCost(u.usd)}` : ""}.`;
}

/** For the step that works now. Nothing for a quick step: it's over before anyone reads it. */
export function stepLine(u: Usual | null | undefined, step: string | undefined): string {
  const s = step === undefined ? undefined : u?.steps[step];
  return s !== undefined && s >= 8 ? `This step usually takes ${aboutTime(s)}.` : "";
}
