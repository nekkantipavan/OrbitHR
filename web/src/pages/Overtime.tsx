import { useState } from "react";
import { useOvertime } from "../api/hooks";
import { AttendanceTabs } from "../components/AttendanceTabs";
import { pillInputClass } from "../components/Form";
import { usePlantChoice } from "../components/PlantSelect";
import { PageHeader, Select, tdClass, thClass } from "../components/ui";
import { ExportCsv } from "../components/ExportCsv";
import { minutesText } from "../lib/attendance";
import { isoDate } from "../lib/shift";

export function Overtime() {
  const { plant, setPlant, plants } = usePlantChoice();
  const today = isoDate(new Date());
  const [from, setFrom] = useState(`${today.slice(0, 8)}01`);
  const [to, setTo] = useState(today);
  const report = useOvertime(plant, from, to);
  const total = report.data?.rows.reduce((sum, r) => sum + r.overtime_minutes, 0) ?? 0;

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
        <input aria-label="From" type="date" className={pillInputClass} value={from} max={to} onChange={(e) => e.target.value && setFrom(e.target.value)} />
        <span className="text-sm text-ink-soft">to</span>
        <input aria-label="To" type="date" className={pillInputClass} value={to} min={from} onChange={(e) => e.target.value && setTo(e.target.value)} />
      </div>
      {report.isError && (
        <p role="alert" className="text-sm">
          Choose a range of at most 93 days, with the end date not before the start.
        </p>
      )}
      {report.data && (
        <ExportCsv
          name={`overtime-${from}-to-${to}`}
          header={["Employee code", "Name", "Days with overtime", "Overtime minutes"]}
          rows={report.data.rows.map((r) => [r.person.employee_code, r.person.name, r.days, r.overtime_minutes])}
        />
      )}
      {report.data && (
        <div className="max-w-3xl overflow-x-auto rounded-panel border border-line bg-surface">
          <table className="w-full text-left text-sm">
            <thead className="bg-wash">
              <tr>
                <th className={thClass}>Employee</th>
                <th className={thClass}>Days with overtime</th>
                <th className={thClass}>Overtime</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line tabular-nums">
              {report.data.rows.map((r) => (
                <tr key={r.person.id}>
                  <td className={tdClass}>
                    <span className="font-medium">{r.person.name}</span>{" "}
                    <span className="text-xs text-ink-soft">{r.person.employee_code}</span>
                  </td>
                  <td className={tdClass}>{r.days}</td>
                  <td className={tdClass}>{minutesText(r.overtime_minutes)}</td>
                </tr>
              ))}
              {report.data.rows.length === 0 && (
                <tr>
                  <td colSpan={3} className="px-4 py-8 text-center text-ink-soft">
                    No overtime in this range. Days must be worked out first.
                  </td>
                </tr>
              )}
            </tbody>
            {report.data.rows.length > 0 && (
              <tfoot className="border-t border-line font-semibold">
                <tr>
                  <td className={tdClass}>Total</td>
                  <td />
                  <td className={`${tdClass} tabular-nums`}>{minutesText(total)}</td>
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      )}
    </div>
  );
}
