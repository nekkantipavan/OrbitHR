import { useState } from "react";
import { useOvertime } from "../api/hooks";
import { AttendanceTabs } from "../components/AttendanceTabs";
import { inputClass } from "../components/Form";
import { PlantSelect, usePlantChoice } from "../components/PlantSelect";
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
    <div className="max-w-3xl space-y-4">
      <h1 className="text-xl font-bold tracking-tight">Overtime</h1>
      <AttendanceTabs />
      <div className="flex flex-wrap items-end gap-3">
        <PlantSelect plant={plant} setPlant={setPlant} plants={plants} />
        <label className="text-sm font-medium">
          From
          <input type="date" className={inputClass} value={from} max={to} onChange={(e) => e.target.value && setFrom(e.target.value)} />
        </label>
        <label className="text-sm font-medium">
          To
          <input type="date" className={inputClass} value={to} min={from} onChange={(e) => e.target.value && setTo(e.target.value)} />
        </label>
      </div>
      {report.isError && (
        <p role="alert" className="text-sm">
          Choose a range of at most 93 days, with the end date not before the start.
        </p>
      )}
      {report.data && (
        <div className="overflow-x-auto rounded-panel border border-line bg-surface">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-ink-soft">
              <tr>
                <th className="px-3 py-2 font-medium">Employee</th>
                <th className="px-3 py-2 font-medium">Days with overtime</th>
                <th className="px-3 py-2 font-medium">Overtime</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line tabular-nums">
              {report.data.rows.map((r) => (
                <tr key={r.person.id}>
                  <td className="px-3 py-2">
                    <span className="font-medium">{r.person.name}</span>{" "}
                    <span className="text-xs text-ink-soft">{r.person.employee_code}</span>
                  </td>
                  <td className="px-3 py-2">{r.days}</td>
                  <td className="px-3 py-2">{minutesText(r.overtime_minutes)}</td>
                </tr>
              ))}
              {report.data.rows.length === 0 && (
                <tr>
                  <td colSpan={3} className="px-3 py-6 text-center text-ink-soft">
                    No overtime in this range. Days must be worked out first.
                  </td>
                </tr>
              )}
            </tbody>
            {report.data.rows.length > 0 && (
              <tfoot className="border-t border-line font-semibold">
                <tr>
                  <td className="px-3 py-2">Total</td>
                  <td />
                  <td className="px-3 py-2 tabular-nums">{minutesText(total)}</td>
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      )}
    </div>
  );
}
