import { useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import { useDaily, useMe, useProcessDay, useRequestCorrection } from "../api/hooks";
import type { AttendanceRow } from "../api/types";
import { AttendanceTabs } from "../components/AttendanceTabs";
import { buttonClass, Field, FormError, inputClass } from "../components/Form";
import { PlantSelect, usePlantChoice } from "../components/PlantSelect";
import { ShiftChip } from "../components/ShiftChip";
import { clock, correctionTimes, minutesText, STATUS_CLASS, STATUS_LABEL } from "../lib/attendance";
import { addDays, isoDate } from "../lib/shift";

const SUMMARY_ORDER = ["present", "half_day", "absent", "missing_punch", "leave", "holiday", "off", "not_processed"];
const fieldsOf = (error: unknown): Record<string, string> => (error instanceof ApiError ? error.fields : {});

export function StatusPill({ status }: { status: string }) {
  return (
    <span className={`inline-flex rounded-control px-2 py-0.5 text-xs font-semibold ${STATUS_CLASS[status] ?? ""}`}>
      {STATUS_LABEL[status] ?? status}
    </span>
  );
}

export function Attendance() {
  const { data: me } = useMe();
  const can = (p: string) => me?.permissions.includes(p) ?? false;
  const { plant, setPlant, plants } = usePlantChoice();
  const [date, setDate] = useState(() => isoDate(new Date()));
  const daily = useDaily(plant, date);
  const process = useProcessDay();
  const [correcting, setCorrecting] = useState<string | null>(null);

  if (daily.isError && !daily.data)
    return (
      <p role="alert" className="text-sm">
        You do not have permission to view attendance.
      </p>
    );

  const rows = daily.data?.rows ?? [];
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold tracking-tight">Attendance</h1>
      <AttendanceTabs />
      <div className="flex flex-wrap items-end gap-3">
        <PlantSelect plant={plant} setPlant={setPlant} plants={plants} />
        <div className="flex items-end gap-2 text-sm">
          <button type="button" className="rounded-control border border-line-strong px-3 py-2" onClick={() => setDate(addDays(date, -1))}>
            Previous day
          </button>
          <label className="font-medium">
            Date
            <input type="date" className={inputClass} value={date} onChange={(e) => e.target.value && setDate(e.target.value)} />
          </label>
          <button type="button" className="rounded-control border border-line-strong px-3 py-2" onClick={() => setDate(addDays(date, 1))}>
            Next day
          </button>
        </div>
        {can("attendance.manage") && (
          <button
            type="button"
            className={buttonClass}
            disabled={process.isPending || !plant}
            onClick={() => process.mutate({ plant, date })}
          >
            Work out this day
          </button>
        )}
      </div>
      {process.isSuccess && (
        <p role="status" className="text-sm text-ink-soft">
          Worked out {process.data.people} {process.data.people === 1 ? "person" : "people"} for {process.data.date}.
        </p>
      )}
      <FormError message={process.error instanceof Error ? process.error.message : undefined} />

      {daily.data && (
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm" aria-label="Summary">
          {SUMMARY_ORDER.filter((k) => daily.data.summary[k]).map((k) => (
            <li key={k} className="flex items-center gap-1.5">
              <StatusPill status={k} />
              <span className="tabular-nums font-medium">{daily.data.summary[k]}</span>
            </li>
          ))}
        </ul>
      )}

      <div className="overflow-x-auto rounded-panel border border-line bg-surface">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line text-ink-soft">
            <tr>
              <th className="px-3 py-2 font-medium">Employee</th>
              <th className="px-3 py-2 font-medium">Shift</th>
              <th className="px-3 py-2 font-medium">In</th>
              <th className="px-3 py-2 font-medium">Out</th>
              <th className="px-3 py-2 font-medium">Worked</th>
              <th className="px-3 py-2 font-medium">Late</th>
              <th className="px-3 py-2 font-medium">Left early</th>
              <th className="px-3 py-2 font-medium">Overtime</th>
              <th className="px-3 py-2 font-medium">Status</th>
              <th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody className="divide-y divide-line tabular-nums">
            {rows.map((r) => (
              <DayRow
                key={r.person.id}
                row={r}
                date={date}
                canCorrect={can("attendance.regularise")}
                open={correcting === r.person.id}
                onToggle={() => setCorrecting(correcting === r.person.id ? null : r.person.id)}
              />
            ))}
            {daily.data && rows.length === 0 && (
              <tr>
                <td colSpan={10} className="px-3 py-6 text-center text-ink-soft">
                  Nobody is employed at this plant on this date.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function DayRow({
  row,
  date,
  canCorrect,
  open,
  onToggle,
}: {
  row: AttendanceRow;
  date: string;
  canCorrect: boolean;
  open: boolean;
  onToggle: () => void;
}) {
  return (
    <>
      <tr>
        <td className="px-3 py-2">
          <div className="font-medium">{row.person.name}</div>
          <div className="text-xs text-ink-soft">{row.person.employee_code}</div>
        </td>
        <td className="px-3 py-2">{row.shift ? <ShiftChip shift={row.shift} /> : "–"}</td>
        <td className="px-3 py-2">{clock(row.first_in)}</td>
        <td className="px-3 py-2">{clock(row.last_out)}</td>
        <td className="px-3 py-2">{minutesText(row.worked_minutes)}</td>
        <td className="px-3 py-2">{minutesText(row.late_minutes)}</td>
        <td className="px-3 py-2">{minutesText(row.early_out_minutes)}</td>
        <td className="px-3 py-2">{minutesText(row.overtime_minutes)}</td>
        <td className="px-3 py-2">
          <StatusPill status={row.status} />
          {row.regularised && <span className="ml-2 text-xs text-ink-soft">Corrected</span>}
        </td>
        <td className="px-3 py-2 text-right">
          {canCorrect && (
            <button type="button" className="text-action underline" aria-expanded={open} onClick={onToggle}>
              {open ? "Close" : `Correct ${row.person.employee_code}`}
            </button>
          )}
        </td>
      </tr>
      {open && (
        <tr>
          <td colSpan={10} className="bg-paper px-3 py-3">
            <CorrectionForm row={row} date={date} onDone={onToggle} />
          </td>
        </tr>
      )}
    </>
  );
}

function CorrectionForm({ row, date, onDone }: { row: AttendanceRow; date: string; onDone: () => void }) {
  const request = useRequestCorrection();
  const [form, setForm] = useState({
    in_time: row.first_in ? clock(row.first_in) : "",
    out_time: row.last_out ? clock(row.last_out) : "",
    reason: "",
  });
  const errors = fieldsOf(request.error);
  function submit(e: FormEvent) {
    e.preventDefault();
    if (!form.in_time || !form.out_time) return;
    request.mutate(
      { person: row.person.id, date, reason: form.reason, ...correctionTimes(date, form.in_time, form.out_time) },
      { onSuccess: onDone },
    );
  }
  return (
    <form onSubmit={submit} className="grid gap-3 sm:grid-cols-4" noValidate>
      <Field label="In time" error={errors.requested_in}>
        <input type="time" className={inputClass} value={form.in_time} onChange={(e) => setForm({ ...form, in_time: e.target.value })} />
      </Field>
      <Field label="Out time" error={errors.requested_out}>
        <input type="time" className={inputClass} value={form.out_time} onChange={(e) => setForm({ ...form, out_time: e.target.value })} />
      </Field>
      <div className="sm:col-span-2">
        <Field label="Reason" error={errors.reason}>
          <input className={inputClass} value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} />
        </Field>
      </div>
      <div className="sm:col-span-4">
        <button type="submit" className={buttonClass} disabled={request.isPending}>
          Send for approval
        </button>
        <FormError message={request.error instanceof ApiError && !Object.keys(errors).length ? request.error.message : errors.date} />
        <p className="mt-2 text-xs text-ink-soft">The day stays as it is until someone else approves the correction.</p>
      </div>
    </form>
  );
}
