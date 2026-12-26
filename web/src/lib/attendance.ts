export const TIME_ZONE = "Asia/Kolkata";

export const STATUS_LABEL: Record<string, string> = {
  present: "Present",
  half_day: "Half day",
  absent: "Absent",
  off: "Off",
  missing_punch: "Missing punch",
  leave: "On leave",
  holiday: "Holiday",
  not_processed: "Not worked out yet",
};

/** Tailwind classes for a status pill. Colour never carries the meaning alone: the label is always shown. */
export const STATUS_CLASS: Record<string, string> = {
  present: "bg-emerald-100 text-emerald-900",
  half_day: "bg-amber-100 text-amber-900",
  absent: "bg-red-100 text-red-900",
  off: "bg-slate-100 text-slate-700",
  missing_punch: "bg-orange-100 text-orange-900",
  leave: "bg-sky-100 text-sky-900",
  holiday: "bg-violet-100 text-violet-900",
  not_processed: "bg-white text-ink-soft ring-1 ring-line-strong",
};

/** Clock time (24 hour) in the company's time zone, or a dash. */
export function clock(iso: string | null | undefined): string {
  if (!iso) return "–";
  return new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: TIME_ZONE,
  }).format(new Date(iso));
}

/** 490 becomes "8h 10m"; zero shows as a dash so empty columns stay quiet. */
export function minutesText(minutes: number | null | undefined): string {
  if (!minutes) return "–";
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return `${m}m`;
  return m === 0 ? `${h}h` : `${h}h ${m}m`;
}

const stamp = (date: string, time: string) => `${date}T${time}:00+05:30`;

function nextDay(date: string): string {
  const d = new Date(`${date}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}

/**
 * In and out clock times for one working day become two timestamps. If the out time is not after the in time the
 * shift ran past midnight, so the out time falls on the next day.
 */
export function correctionTimes(date: string, inTime: string, outTime: string): { requested_in: string; requested_out: string } {
  const out = outTime > inTime ? date : nextDay(date);
  return { requested_in: stamp(date, inTime), requested_out: stamp(out, outTime) };
}

/** "06 Jan, 09:00" in the company's time zone, for when a device was last heard from. */
export function dateClock(iso: string | null | undefined): string {
  if (!iso) return "–";
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: TIME_ZONE,
  }).format(new Date(iso));
}
