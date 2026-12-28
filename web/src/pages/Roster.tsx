import { useEffect, useState } from "react";
import {
  useMe,
  useOrgLists,
  useRoster,
  useRosterRest,
  useSetOverride,
} from "../api/hooks";
import type { RosterCell } from "../api/types";
import { inputClass, ghostButtonClass } from "../components/Form";
import { ShiftChip } from "../components/ShiftChip";
import { addDays, DAY_NAMES, isoDate, weekStart } from "../lib/shift";
import { PageHeader } from "../components/ui";

const OFF = "__off__";
const SCHEDULED = "__scheduled__";

export function Roster() {
  const { data: me } = useMe();
  const canManage = me?.permissions.includes("roster.manage") ?? false;
  const { plants } = useOrgLists(true);
  const [plant, setPlant] = useState("");
  const [week, setWeek] = useState(() => weekStart(isoDate(new Date())));
  const [editing, setEditing] = useState<{
    person: string;
    date: string;
  } | null>(null);
  const roster = useRoster(plant, week);
  const override = useSetOverride();
  const rest = useRosterRest(
    plant,
    week,
    me?.permissions.includes("attendance.view") ?? false,
  );

  useEffect(() => {
    if (!plant && plants.length) setPlant(plants[0].id);
  }, [plant, plants]);

  function choose(person: string, date: string, value: string) {
    setEditing(null);
    if (value === SCHEDULED)
      override.mutate({ person, date, shift: null, clear: true });
    else override.mutate({ person, date, shift: value === OFF ? null : value });
  }

  const cellText = (c: RosterCell) =>
    !c.in_plant ? "" : c.shift ? undefined : "Off";

  return (
    <div className="space-y-4">
      <PageHeader
        title="Roster"
        subtitle="Who works which shift, week by week. Change one day for one person here."
      />
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm font-medium">
          Plant
          <select
            className={`${inputClass} min-w-48`}
            value={plant}
            onChange={(e) => setPlant(e.target.value)}
          >
            {plants.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <div className="flex items-center gap-2 text-sm">
          <button
            type="button"
            className={ghostButtonClass}
            onClick={() => setWeek(addDays(week, -7))}
          >
            Previous week
          </button>
          <span className="tabular-nums font-medium" aria-live="polite">
            Week of {week}
          </span>
          <button
            type="button"
            className={ghostButtonClass}
            onClick={() => setWeek(addDays(week, 7))}
          >
            Next week
          </button>
          <button
            type="button"
            className="px-2 py-2 text-sm font-medium underline"
            onClick={() => setWeek(weekStart(isoDate(new Date())))}
          >
            This week
          </button>
        </div>
      </div>

      {roster.isError && (
        <p role="alert" className="text-sm">
          Could not load the roster. You may not have permission to see it.
        </p>
      )}
      {override.isError && (
        <p role="alert" className="text-sm text-danger">
          {override.error.message}
        </p>
      )}
      {(rest.data?.warnings.length ?? 0) > 0 && (
        <div
          role="status"
          className="rounded-control border border-warn/40 bg-warn/10 p-3 text-sm"
        >
          <p className="font-medium">
            Less than {rest.data?.required} hours of rest between shifts
          </p>
          <ul className="mt-1 list-disc pl-5">
            {rest.data?.warnings.map((w) => (
              <li key={`${w.person.id}-${w.date}`}>
                {w.person.name} on {w.date}:{" "}
                {w.rest_hours < 0 ? "shifts overlap" : `${w.rest_hours} hours`}
              </li>
            ))}
          </ul>
        </div>
      )}
      {roster.data && roster.data.rows.length === 0 && (
        <p className="text-sm text-ink-soft">
          No one is posted to this plant that week.
        </p>
      )}
      {roster.data && roster.data.rows.length > 0 && (
        <div className="overflow-x-auto rounded-panel border border-line bg-surface">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs text-ink-soft">
                <th className="px-3 py-2 font-medium">Employee</th>
                {roster.data.days.map((d, i) => (
                  <th key={d} className="px-2 py-2 font-medium tabular-nums">
                    {DAY_NAMES[i]} {d.slice(8)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {roster.data.rows.map((row) => (
                <tr
                  key={row.person.id}
                  className="border-b border-line last:border-0"
                >
                  <th className="whitespace-nowrap px-3 py-2 text-left font-medium">
                    {row.person.name}
                    <span className="ml-2 tabular-nums font-normal text-ink-soft">
                      {row.person.employee_code}
                    </span>
                  </th>
                  {row.days.map((cell) => {
                    const isEditing =
                      editing?.person === row.person.id &&
                      editing.date === cell.date;
                    const label = `${row.person.name}, ${cell.date}`;
                    return (
                      <td key={cell.date} className="px-2 py-1.5">
                        {isEditing ? (
                          <select
                            autoFocus
                            aria-label={`Shift for ${label}`}
                            className="rounded-control border border-line-strong bg-surface px-1 py-1 text-xs"
                            defaultValue={
                              cell.source === "override"
                                ? cell.shift
                                  ? cell.shift.id
                                  : OFF
                                : SCHEDULED
                            }
                            onChange={(e) =>
                              choose(row.person.id, cell.date, e.target.value)
                            }
                            onBlur={() => setEditing(null)}
                          >
                            <option value={SCHEDULED}>As scheduled</option>
                            {roster.data.shifts.map((s) => (
                              <option key={s.id} value={s.id}>
                                {s.code}
                              </option>
                            ))}
                            <option value={OFF}>Day off</option>
                          </select>
                        ) : !cell.in_plant ? (
                          <span className="text-ink-soft/60">-</span>
                        ) : (
                          <button
                            type="button"
                            disabled={!canManage}
                            aria-label={label}
                            onClick={() =>
                              setEditing({
                                person: row.person.id,
                                date: cell.date,
                              })
                            }
                            className="inline-flex min-w-10 items-center gap-1 rounded-control text-left disabled:cursor-default"
                            title={
                              cell.source === "override"
                                ? "Changed for this day"
                                : undefined
                            }
                          >
                            {cell.shift ? (
                              <ShiftChip shift={cell.shift} />
                            ) : (
                              <span className="text-ink-soft">
                                {cellText(cell) ?? "Not set"}
                              </span>
                            )}
                            {cell.source === "override" && (
                              <span
                                aria-label="changed for this day"
                                className="h-1.5 w-1.5 rounded-full bg-ink"
                              />
                            )}
                          </button>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {canManage && roster.data && roster.data.rows.length > 0 && (
        <p className="text-xs text-ink-soft">
          Select a day to swap a shift or give a day off. A dot marks a day
          changed from the schedule.
        </p>
      )}
    </div>
  );
}
