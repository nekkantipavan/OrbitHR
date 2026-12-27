import { CalendarRange, CheckCircle2, UserX, Users } from "lucide-react";
import { useState } from "react";
import { useAttendanceReport } from "../api/hooks";
import { AttendanceTabs } from "../components/AttendanceTabs";
import { pillInputClass } from "../components/Form";
import { usePlantChoice } from "../components/PlantSelect";
import { PageHeader, SearchBox, Select, StatCard, tdClass, thClass } from "../components/ui";
import { ExportCsv } from "../components/ExportCsv";
import { minutesText } from "../lib/attendance";
import { isoDate } from "../lib/shift";

const short = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "2-digit", month: "short" });

export function AttendanceReport() {
  const { plant, setPlant, plants } = usePlantChoice();
  const today = isoDate(new Date());
  const [from, setFrom] = useState(`${today.slice(0, 8)}01`);
  const [to, setTo] = useState(today);
  const [search, setSearch] = useState("");
  const report = useAttendanceReport(plant, from, to);
  const t = report.data?.totals ?? {};
  const q = search.trim().toLowerCase();
  const rows = (report.data?.rows ?? []).filter((r) => !q || r.person.name.toLowerCase().includes(q) || r.person.employee_code.toLowerCase().includes(q));
  const present = (t.present ?? 0) + (t.half_day ?? 0);
  const share = t.marked ? Math.round((present / t.marked) * 100) : 0;

  return (
    <div>
      <PageHeader title="Attendance" subtitle="Mark and review the day, see each person's month, and run reports by date range." onRefresh={() => report.refetch()} />
      <AttendanceTabs />
      <div className="mb-5 flex flex-wrap items-center gap-2">
        <Select aria-label="Plant" value={plant} onChange={(e) => setPlant(e.target.value)}>
          {plants.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </Select>
        <label className="sr-only" htmlFor="rep-from">
          From
        </label>
        <input id="rep-from" type="date" className={pillInputClass} value={from} max={to} onChange={(e) => e.target.value && setFrom(e.target.value)} />
        <span className="text-sm text-ink-soft">to</span>
        <label className="sr-only" htmlFor="rep-to">
          To
        </label>
        <input id="rep-to" type="date" className={pillInputClass} value={to} min={from} onChange={(e) => e.target.value && setTo(e.target.value)} />
      </div>
      {report.isError && (
        <p role="alert" className="mb-4 text-sm">
          Choose a range of at most 93 days, with the end date not before the start.
        </p>
      )}
      {report.data && (
        <>
          <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard index={1} icon={CalendarRange} title="Range" hint="Calendar days in the period" tint="blue" value={report.data.days} unit="days" tag="Range" footer={`${short(from)} to ${short(to)}`} />
            <StatCard index={2} icon={CheckCircle2} title="Present" hint="Present marks, as a share of all marks" tint="mint" value={present} unit="days" tag={`${share}%`} footer={`${t.late_days ?? 0} late · ${t.late_minutes ?? 0} min`} />
            <StatCard index={3} icon={UserX} title="Absent" hint="Absent marks in the period" tint="sand" value={t.absent ?? 0} unit="days" tag={t.absent ? "Check" : "Clear"} tone={t.absent ? "bad" : "good"} footer={`${t.leave ?? 0} leave · ${t.half_day ?? 0} half day`} />
            <StatCard index={4} icon={Users} title="Staff" hint="Employed at this plant in the period" tint="mint" value={t.staff ?? 0} unit="people" tag={`${(t.staff ?? 0) - rows.filter((r) => r.marked > 0).length} no marks`} footer={`${t.marked ?? 0} marked days`} />
          </div>
          <div className="mb-4">
            <SearchBox label="Search staff" placeholder="Search by name or code" value={search} onChange={setSearch} />
          </div>
          <ExportCsv
            name={`attendance-${from}-to-${to}`}
            header={["Employee code", "Name", "Present", "Absent", "Leave", "Half day", "Missing punch", "Late days", "Late minutes"]}
            rows={rows.map((r) => [r.person.employee_code, r.person.name, r.present, r.absent, r.leave, r.half_day, r.missing_punch, r.late_days, r.late_minutes])}
          />
          <div className="overflow-x-auto rounded-panel border border-line bg-surface">
            <table className="w-full min-w-[48rem] text-left text-sm">
              <thead className="bg-wash">
                <tr>
                  <th className={thClass}>Employee</th>
                  <th className={`${thClass} text-right`}>Present</th>
                  <th className={`${thClass} text-right`}>Absent</th>
                  <th className={`${thClass} text-right`}>Leave</th>
                  <th className={`${thClass} text-right`}>Half day</th>
                  <th className={`${thClass} text-right`}>Missing punch</th>
                  <th className={`${thClass} text-right`}>Late</th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {rows.map((r) => (
                  <tr key={r.person.id} className="border-t border-line hover:bg-wash/70">
                    <td className={tdClass}>
                      <div className="font-semibold">{r.person.name}</div>
                      <div className="text-xs text-ink-soft">{r.person.employee_code}</div>
                    </td>
                    <td className={`${tdClass} text-right`}>{r.present}</td>
                    <td className={`${tdClass} text-right`}>{r.absent}</td>
                    <td className={`${tdClass} text-right`}>{r.leave}</td>
                    <td className={`${tdClass} text-right`}>{r.half_day}</td>
                    <td className={`${tdClass} text-right`}>{r.missing_punch}</td>
                    <td className={`${tdClass} text-right`}>{r.late_days ? `${r.late_days} · ${minutesText(r.late_minutes)}` : "–"}</td>
                  </tr>
                ))}
                {rows.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-ink-soft">
                      Nobody to show for this period.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
