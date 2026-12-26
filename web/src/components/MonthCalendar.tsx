import { ChevronLeft, ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { addDays, DAY_NAMES, isoDate, weekStart } from "../lib/shift";

const MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export const thisMonth = () => isoDate(new Date()).slice(0, 7);

export function addMonths(month: string, n: number): string {
  const [y, m] = month.split("-").map(Number);
  const d = new Date(y, m - 1 + n, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

export function monthTitle(month: string): string {
  const [y, m] = month.split("-").map(Number);
  return `${MONTH_NAMES[m - 1]} ${y}`;
}

/** First and last day of a month as ISO dates. */
export function monthBounds(month: string): { from: string; to: string } {
  const [y, m] = month.split("-").map(Number);
  return { from: `${month}-01`, to: isoDate(new Date(y, m, 0)) };
}

/** Previous / next buttons around the month name. */
export function MonthSwitch({ month, onChange }: { month: string; onChange: (m: string) => void }) {
  return (
    <div className="flex items-center gap-3">
      <button type="button" aria-label="Previous month" onClick={() => onChange(addMonths(month, -1))} className="grid size-10 place-items-center rounded-full border border-line-strong hover:bg-wash">
        <ChevronLeft size={16} aria-hidden />
      </button>
      <span aria-live="polite" className="min-w-36 text-center text-sm font-semibold">
        {monthTitle(month)}
      </span>
      <button type="button" aria-label="Next month" onClick={() => onChange(addMonths(month, 1))} className="grid size-10 place-items-center rounded-full border border-line-strong hover:bg-wash">
        <ChevronRight size={16} aria-hidden />
      </button>
    </div>
  );
}

/** A month grid, Monday first. Days outside the month are faded; today has an outline; the chosen day is filled. */
export function MonthCalendar({
  month,
  selected,
  onSelect,
  renderDay,
}: {
  month: string;
  selected?: string;
  onSelect?: (date: string) => void;
  renderDay?: (date: string) => ReactNode;
}) {
  const { from, to } = monthBounds(month);
  const start = weekStart(from);
  const weeks: string[][] = [];
  for (let cursor = start; cursor <= to || weeks.length === 0; cursor = addDays(cursor, 7)) {
    weeks.push(Array.from({ length: 7 }, (_, i) => addDays(cursor, i)));
  }
  const today = isoDate(new Date());
  return (
    <div role="grid" aria-label={monthTitle(month)} className="overflow-hidden rounded-panel border border-line">
      <div role="row" className="grid grid-cols-7 border-b border-line bg-surface">
        {DAY_NAMES.map((d) => (
          <div key={d} role="columnheader" className="py-3 text-center text-xs font-semibold uppercase tracking-wide text-ink-soft">
            {d}
          </div>
        ))}
      </div>
      {weeks.map((week) => (
        <div role="row" key={week[0]} className="grid grid-cols-7">
          {week.map((day) => {
            const inMonth = day >= from && day <= to;
            const chosen = day === selected;
            return (
              <button
                key={day}
                type="button"
                role="gridcell"
                aria-label={day}
                aria-selected={chosen}
                onClick={() => onSelect?.(day)}
                className={`min-h-20 border-b border-r border-line p-2 text-left align-top text-sm last:border-r-0 hover:bg-wash md:min-h-24 ${
                  chosen ? "bg-wash outline outline-2 -outline-offset-2 outline-ink" : day === today ? "outline outline-1 -outline-offset-1 outline-ink" : ""
                }`}
              >
                <span className={`block font-medium tabular-nums ${inMonth ? "" : "text-ink-soft/40"}`}>{Number(day.slice(8))}</span>
                {inMonth && renderDay?.(day)}
              </button>
            );
          })}
        </div>
      ))}
    </div>
  );
}
