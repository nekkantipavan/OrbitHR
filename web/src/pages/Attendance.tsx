import { CalendarCheck, CalendarOff, ChevronLeft, ChevronRight, ClipboardCheck, Users } from "lucide-react";
import { useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import { useDaily, useMe, useProcessDay, useRequestCorrection } from "../api/hooks";
import type { AttendanceRow } from "../api/types";
import { AttendanceTabs } from "../components/AttendanceTabs";
import { buttonClass, Field, FormError, ghostButtonClass, inputClass, pillInputClass } from "../components/Form";
import { usePlantChoice } from "../components/PlantSelect";
import { ShiftChip } from "../components/ShiftChip";
import { PageHeader, SearchBox, Select, StatCard, StatusPill, tdClass, thClass } from "../components/ui";
import { ExportCsv } from "../components/ExportCsv";
import { clock, correctionTimes, minutesText, STATUS_LABEL } from "../lib/attendance";
import { addDays, isoDate } from "../lib/shift";

const SUMMARY_ORDER = ["present", "half_day", "absent", "missing_punch", "leave", "holiday", "off", "not_processed"];
const fieldsOf = (error: unknown): Record<string, string> => (error instanceof ApiError ? error.fields : {});

export function Attendance() {
  const { data: me } = useMe();
  const can = (p: string) => me?.permissions.includes(p) ?? false;
  const { plant, setPlant, plants } = usePlantChoice();
  const [date, setDate] = useState(() => isoDate(new Date()));
  const [search, setSearch] = useState("");
  const daily = useDaily(plant, date);
  const process = useProcessDay();
  const [correcting, setCorrecting] = useState<string | null>(null);

  if (daily.isError && !daily.data)
    return (
      <p role="alert" className="text-sm">
        You do not have permission to view attendance.
      </p>
    );

  const all = daily.data?.rows ?? [];
  const q = search.trim().toLowerCase();
  const rows = q ? all.filter((r) => r.person.name.toLowerCase().includes(q) || r.person.employee_code.toLowerCase().includes(q)) : all;
  const s = daily.data?.summary ?? {};
  const marked = all.length - (s.not_processed ?? 0);
  return (
    <div>
      <PageHeader
        title="Attendance"
        subtitle="Mark and review the day, see each person's month, and run reports by date range."
        onRefresh={() => daily.refetch()}
        actions={
          can("attendance.manage") && (
            <button type="button" className={buttonClass} disabled={process.isPending || !plant} onClick={() => process.mutate({ plant, date })}>
              Work out this day
            </button>
          )
        }
      />
      <AttendanceTabs />

      {daily.data && (
        <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            index={1}
            icon={ClipboardCheck}
            title="Day"
            hint="Statuses recorded"
            tint="blue"
            value={marked}
            unit="marked"
            tag={all.length ? `${Math.round((marked / all.length) * 100)}%` : "0%"}
            footer={
              <span>
                <span className="text-good">{s.present ?? 0} present</span> · <span className="text-danger">{s.absent ?? 0} absent</span>
              </span>
            }
          />
          <StatCard index={2} icon={CalendarOff} title="Leave" hint="On approved leave" tint="sand" value={s.leave ?? 0} unit="today" tag="Approved" />
          <StatCard
            index={3}
            icon={CalendarCheck}
            title="Not marked"
            hint="Staff without a status"
            tint="sand"
            value={s.not_processed ?? 0}
            unit={`of ${all.length}`}
            tag={s.not_processed ? "Action" : "Clear"}
            tone={s.not_processed ? "bad" : "good"}
          />
          <StatCard index={4} icon={Users} title="Headcount" hint="Employed at this plant" tint="mint" value={all.length} unit="people" tag="Active" />
        </div>
      )}

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SearchBox label="Search staff" placeholder="Search by name or code" value={search} onChange={setSearch} />
        <div className="ml-auto flex flex-wrap items-center gap-2">
          <Select aria-label="Plant" value={plant} onChange={(e) => setPlant(e.target.value)}>
            {plants.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
          <button type="button" aria-label="Previous day" className="grid size-10 place-items-center rounded-full border border-line-strong hover:bg-wash" onClick={() => setDate(addDays(date, -1))}>
            <ChevronLeft size={16} aria-hidden />
          </button>
          <label className="sr-only" htmlFor="att-date">
            Date
          </label>
          <input id="att-date" type="date" className={pillInputClass} value={date} onChange={(e) => e.target.value && setDate(e.target.value)} />
          <button type="button" aria-label="Next day" className="grid size-10 place-items-center rounded-full border border-line-strong hover:bg-wash" onClick={() => setDate(addDays(date, 1))}>
            <ChevronRight size={16} aria-hidden />
          </button>
        </div>
      </div>

      {process.isSuccess && (
        <p role="status" className="mb-3 text-sm text-ink-soft">
          Worked out {process.data.people} {process.data.people === 1 ? "person" : "people"} for {process.data.date}.
        </p>
      )}
      <FormError message={process.error instanceof Error ? process.error.message : undefined} />

      {daily.data && (
        <ul className="mb-4 flex flex-wrap gap-2" aria-label="Summary">
          {SUMMARY_ORDER.filter((k) => s[k]).map((k) => (
            <li key={k} className="flex items-center gap-2 rounded-full bg-wash py-1 pl-1 pr-3 text-sm">
              <StatusPill status={k} small />
              <span className="font-semibold tabular-nums" title={STATUS_LABEL[k]}>
                {s[k]}
              </span>
            </li>
          ))}
        </ul>
      )}

      <ExportCsv
        name={`attendance-${date}`}
        header={["Employee code", "Name", "Status", "Worked minutes", "Late minutes", "Overtime minutes"]}
        rows={rows.map((r) => [r.person.employee_code, r.person.name, r.status, r.worked_minutes, r.late_minutes, r.overtime_minutes])}
      />
      <div className="overflow-x-auto rounded-panel border border-line bg-surface">
        <table className="w-full min-w-[56rem] text-left text-sm">
          <thead className="bg-wash">
            <tr>
              <th className={thClass}>Employee</th>
              <th className={thClass}>Shift</th>
              <th className={thClass}>In</th>
              <th className={thClass}>Out</th>
              <th className={thClass}>Worked</th>
              <th className={thClass}>Late</th>
              <th className={thClass}>Left early</th>
              <th className={thClass}>Overtime</th>
              <th className={thClass}>Status</th>
              <th className={thClass}>
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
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
                <td colSpan={10} className="px-4 py-8 text-center text-ink-soft">
                  {q ? `Nobody matches “${search}”.` : "Nobody is employed at this plant on this date."}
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
      <tr className="border-t border-line hover:bg-wash/70">
        <td className={tdClass}>
          <div className="font-semibold">{row.person.name}</div>
          <div className="text-xs text-ink-soft">
            {row.person.employee_code} · {row.designation}
          </div>
        </td>
        <td className={tdClass}>{row.shift ? <ShiftChip shift={row.shift} /> : "–"}</td>
        <td className={tdClass}>{clock(row.first_in)}</td>
        <td className={tdClass}>{clock(row.last_out)}</td>
        <td className={tdClass}>{minutesText(row.worked_minutes)}</td>
        <td className={tdClass}>{minutesText(row.late_minutes)}</td>
        <td className={tdClass}>{minutesText(row.early_out_minutes)}</td>
        <td className={tdClass}>{minutesText(row.overtime_minutes)}</td>
        <td className={tdClass}>
          <StatusPill status={row.status} />
          {row.regularised && <span className="ml-2 text-xs text-ink-soft">Corrected</span>}
        </td>
        <td className={`${tdClass} text-right`}>
          {canCorrect && (
            <button
              type="button"
              className={`${ghostButtonClass} !px-3 !py-1.5 text-xs`}
              aria-label={open ? "Close" : `Correct ${row.person.employee_code}`}
              aria-expanded={open}
              onClick={onToggle}
            >
              {open ? "Close" : "Correct"}
            </button>
          )}
        </td>
      </tr>
      {open && (
        <tr>
          <td colSpan={10} className="bg-wash px-4 py-4">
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
