import { CalendarDays } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { usePersonAttendance } from "../api/hooks";
import { AttendanceTabs } from "../components/AttendanceTabs";
import { MonthCalendar, monthBounds, MonthSwitch, thisMonth } from "../components/MonthCalendar";
import { PersonPicker } from "../components/PersonPicker";
import { ShiftChip } from "../components/ShiftChip";
import { EmptyState, PageHeader, StatusPill } from "../components/ui";
import { clock, minutesText, STATUS_LABEL } from "../lib/attendance";
import { isoDate } from "../lib/shift";

const longDate = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", year: "numeric" });

/** One person's month, day by day. The person can come from the address (?person=) so other pages can link here. */
export function AttendanceCalendar() {
  const [params, setParams] = useSearchParams();
  const person = params.get("person") ?? "";
  const [month, setMonth] = useState(thisMonth);
  const [selected, setSelected] = useState(isoDate(new Date()));
  const { from, to } = monthBounds(month);
  const data = usePersonAttendance(person, from, to);
  const byDate = new Map((data.data?.days ?? []).map((d) => [d.date, d]));
  const day = byDate.get(selected);
  const counts: Record<string, number> = {};
  for (const d of data.data?.days ?? []) counts[d.status] = (counts[d.status] ?? 0) + 1;

  return (
    <div>
      <PageHeader title="Attendance" subtitle="Mark and review the day, see each person's month, and run reports by date range." onRefresh={() => data.refetch()} />
      <AttendanceTabs />
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div className="w-full min-w-0 lg:w-auto lg:flex-1">
          <PersonPicker value={person} onChange={(id) => setParams(id ? { person: id } : {}, { replace: true })} />
        </div>
        <MonthSwitch month={month} onChange={setMonth} />
      </div>

      {data.isError && (
        <p role="alert" className="text-sm">
          You do not have permission to view attendance.
        </p>
      )}
      {!person && !data.isError && <EmptyState icon={CalendarDays} title="Choose an employee" text="Their month will show here, one status for every day." />}
      {person && data.data && (
        <div className="grid gap-5 lg:grid-cols-[1fr_20rem]">
          <MonthCalendar
            month={month}
            selected={selected}
            onSelect={setSelected}
            renderDay={(d) => {
              const row = byDate.get(d);
              return row ? (
                <span className="mt-1 block space-y-1">
                  <StatusPill status={row.status} small />
                  {row.worked_minutes ? <span className="block text-[11px] tabular-nums text-ink-soft">{minutesText(row.worked_minutes)}</span> : null}
                </span>
              ) : null;
            }}
          />
          <aside aria-label="Day details" className="space-y-5 rounded-panel border border-line p-5">
            <div>
              <h2 className="text-base font-semibold">{data.data.person.name}</h2>
              <p className="text-sm text-ink-soft">{data.data.person.employee_code}</p>
            </div>
            <div>
              <h3 className="text-sm font-semibold">{longDate(selected)}</h3>
              {day ? (
                <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
                  <dt className="text-ink-soft">Status</dt>
                  <dd>
                    <StatusPill status={day.status} />
                  </dd>
                  <dt className="text-ink-soft">Shift</dt>
                  <dd>{day.shift ? <ShiftChip shift={day.shift} /> : "–"}</dd>
                  <dt className="text-ink-soft">In</dt>
                  <dd className="tabular-nums">{clock(day.first_in)}</dd>
                  <dt className="text-ink-soft">Out</dt>
                  <dd className="tabular-nums">{clock(day.last_out)}</dd>
                  <dt className="text-ink-soft">Worked</dt>
                  <dd className="tabular-nums">{minutesText(day.worked_minutes)}</dd>
                  <dt className="text-ink-soft">Late</dt>
                  <dd className="tabular-nums">{minutesText(day.late_minutes)}</dd>
                  <dt className="text-ink-soft">Overtime</dt>
                  <dd className="tabular-nums">{minutesText(day.overtime_minutes)}</dd>
                </dl>
              ) : (
                <p className="mt-2 text-sm text-ink-soft">Nothing recorded for this day.</p>
              )}
            </div>
            <div>
              <h3 className="text-sm font-semibold">This month</h3>
              {Object.keys(counts).length === 0 ? (
                <p className="mt-2 text-sm text-ink-soft">No days recorded yet.</p>
              ) : (
                <ul className="mt-2 space-y-1.5 text-sm">
                  {Object.entries(counts).map(([status, n]) => (
                    <li key={status} className="flex items-center justify-between">
                      <span>{STATUS_LABEL[status] ?? status}</span>
                      <span className="font-semibold tabular-nums">{n}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
