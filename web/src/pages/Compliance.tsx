import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import { AttendanceTabs } from "../components/AttendanceTabs";
import { ExportCsv } from "../components/ExportCsv";
import { FormError, inputClass, Panel } from "../components/Form";
import { usePlantChoice } from "../components/PlantSelect";
import { PageHeader, Select, tdClass, thClass } from "../components/ui";
import { isoDate } from "../lib/shift";

type Who = { id: string; employee_code: string; name: string };
type Finding = { person: Who; rule: string; date: string; value: number; limit: number };

const RULE: Record<string, (f: Finding) => string> = {
  week_hours: (f) => `${f.value} hours in the week (limit ${f.limit})`,
  day_hours: (f) => `${f.value} hours in one day (limit ${f.limit})`,
  no_rest_day: (f) => `${f.value} days in a row without a day off (limit ${f.limit})`,
  rest_between: (f) => `Only ${f.value} hours' rest before this day (least ${f.limit})`,
  quarter_overtime: (f) => `${f.value} hours of overtime this quarter (limit ${f.limit})`,
};

function PlantPicker({ plant, setPlant, plants }: { plant: string; setPlant: (v: string) => void; plants: { id: string; name: string }[] }) {
  return (
    <Select aria-label="Plant" value={plant} onChange={(e) => setPlant(e.target.value)}>
      {plants.map((p) => (
        <option key={p.id} value={p.id}>
          {p.name}
        </option>
      ))}
    </Select>
  );
}

export function Compliance() {
  const { plant, setPlant, plants } = usePlantChoice();
  const [to, setTo] = useState(() => isoDate(new Date()));
  const [from, setFrom] = useState(() => `${isoDate(new Date()).slice(0, 8)}01`);
  const report = useQuery({
    queryKey: ["compliance", plant, from, to],
    enabled: Boolean(plant),
    queryFn: () => api<{ findings: Finding[] }>(`/attendance/compliance?plant=${plant}&from=${from}&to=${to}`),
  });
  const rows = report.data?.findings ?? [];
  return (
    <div>
      <PageHeader title="Attendance" subtitle="Working-time limits that were crossed. Set the limits under Attendance settings." />
      <AttendanceTabs />
      <div className="mb-5 flex flex-wrap items-center gap-2">
        <PlantPicker plant={plant} setPlant={setPlant} plants={plants} />
        <input aria-label="From" type="date" className={`${inputClass} w-auto`} value={from} max={to} onChange={(e) => e.target.value && setFrom(e.target.value)} />
        <span className="text-sm text-ink-soft">to</span>
        <input aria-label="To" type="date" className={`${inputClass} w-auto`} value={to} min={from} onChange={(e) => e.target.value && setTo(e.target.value)} />
      </div>
      <FormError message={report.error?.message} />
      {report.data && (
        <Panel title={rows.length === 0 ? "Nothing over the limits" : `${rows.length} to look at`}>
          <ExportCsv
            name={`compliance-${from}-to-${to}`}
            header={["Employee code", "Name", "Date", "Finding"]}
            rows={rows.map((f) => [f.person.employee_code, f.person.name, f.date, RULE[f.rule]?.(f) ?? f.rule])}
          />
          <ul className="divide-y divide-line text-sm">
            {rows.map((f) => (
              <li key={`${f.person.id}-${f.rule}-${f.date}`} className="py-2">
                <span className="font-medium">
                  {f.person.employee_code} {f.person.name}
                </span>
                <span className="block text-ink-soft">
                  {f.date}: {RULE[f.rule]?.(f) ?? f.rule}
                </span>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </div>
  );
}

type MusterData = { days: number; rows: { person: Who; marks: string[]; present: number; absent: number; leave: number; overtime_minutes: number }[] };

export function Muster() {
  const { plant, setPlant, plants } = usePlantChoice();
  const [month, setMonth] = useState(() => isoDate(new Date()).slice(0, 7));
  const muster = useQuery({
    queryKey: ["muster", plant, month],
    enabled: Boolean(plant),
    queryFn: () => api<MusterData>(`/attendance/muster?plant=${plant}&month=${month}`),
  });
  const d = muster.data;
  const numbers = d ? Array.from({ length: d.days }, (_, i) => i + 1) : [];
  return (
    <div>
      <PageHeader title="Attendance" subtitle="Muster roll: P present, H half day, A absent, O day off, L leave, HD holiday, M missing punch." />
      <AttendanceTabs />
      <div className="mb-5 flex flex-wrap items-center gap-2">
        <PlantPicker plant={plant} setPlant={setPlant} plants={plants} />
        <input aria-label="Month" type="month" className={`${inputClass} w-auto`} value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} />
      </div>
      <FormError message={muster.error?.message} />
      {d && (
        <>
          <ExportCsv
            name={`muster-${month}`}
            header={["Employee code", "Name", ...numbers.map(String), "Present", "Absent", "Leave", "Overtime hours"]}
            rows={d.rows.map((r) => [r.person.employee_code, r.person.name, ...r.marks, r.present, r.absent, r.leave, Math.round((r.overtime_minutes / 60) * 100) / 100])}
          />
          <div className="overflow-x-auto rounded-panel border border-line bg-surface">
            <table className="text-left text-xs">
              <thead className="bg-wash">
                <tr>
                  <th className={thClass}>Employee</th>
                  {numbers.map((n) => (
                    <th key={n} className="px-1 text-center">
                      {n}
                    </th>
                  ))}
                  <th className={thClass}>Present</th>
                </tr>
              </thead>
              <tbody>
                {d.rows.map((r) => (
                  <tr key={r.person.id} className="border-t border-line">
                    <td className={`${tdClass} whitespace-nowrap`}>
                      {r.person.employee_code} {r.person.name}
                    </td>
                    {r.marks.map((m, i) => (
                      <td key={i} className="px-1 text-center">
                        {m}
                      </td>
                    ))}
                    <td className={tdClass}>{r.present}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
