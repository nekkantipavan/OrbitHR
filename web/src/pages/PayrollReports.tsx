import { useState } from "react";
import { usePayrollReport, usePlants, type BonusReport, type GratuityReport } from "../api/hooks";
import { Field, FormError, inputClass, Panel } from "../components/Form";
import { ExportCsv } from "../components/ExportCsv";
import { PageHeader, Select, Tabs, tdClass, thClass } from "../components/ui";
import { rupees } from "../lib/money";

export function PayrollReports() {
  const plants = usePlants();
  const [tab, setTab] = useState<"bonus" | "gratuity">("bonus");
  const [chosen, setChosen] = useState("");
  const [year, setYear] = useState(() => String(new Date().getFullYear() - (new Date().getMonth() < 3 ? 1 : 0)));
  const plant = chosen || (plants.data?.[0]?.id ?? "");
  const bonus = usePayrollReport<BonusReport>(`bonus?plant=${plant}&year=${year}`, tab === "bonus" && Boolean(plant) && year.length === 4);
  const gratuity = usePayrollReport<GratuityReport>(`gratuity?plant=${plant}`, tab === "gratuity" && Boolean(plant));
  return (
    <div className="max-w-5xl space-y-5">
      <PageHeader title="Payroll reports" subtitle="Worked out from the rules you enter in Payroll settings." />
      <Tabs tabs={[{ key: "bonus", label: "Bonus" }, { key: "gratuity", label: "Gratuity" }]} active={tab} onChange={setTab} />
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Plant">
          <Select value={plant} onChange={(e) => setChosen(e.target.value)}>
            {(plants.data ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
        </Field>
        {tab === "bonus" && (
          <Field label="Financial year starting April">
            <input inputMode="numeric" className={inputClass} value={year} onChange={(e) => setYear(e.target.value)} />
          </Field>
        )}
      </div>
      {tab === "bonus" && (
        <Panel title="Bonus owed">
          <FormError message={bonus.error?.message} />
          {bonus.data && (
            <Table
              heads={["Employee", "Days", "Wage counted", "Bonus"]}
              rows={bonus.data.rows.map((r) => [`${r.employee_code} ${r.name}`, r.days, rupees(r.wage), rupees(r.bonus)])}
              total={rupees(bonus.data.total)}
            />
          )}
        </Panel>
      )}
      {tab === "gratuity" && (
        <Panel title="Gratuity owed if each person left today">
          <FormError message={gratuity.error?.message} />
          {gratuity.data && (
            <Table
              heads={["Employee", "Joined", "Years", "Gratuity"]}
              rows={gratuity.data.rows.map((r) => [
                `${r.employee_code} ${r.name}`,
                r.joined,
                String(r.years),
                r.eligible ? rupees(r.amount) : "Not yet eligible",
              ])}
              total={rupees(gratuity.data.total)}
            />
          )}
        </Panel>
      )}
    </div>
  );
}

function Table({ heads, rows, total }: { heads: string[]; rows: string[][]; total: string }) {
  if (rows.length === 0) return <p className="text-sm text-ink-soft">No one to show.</p>;
  return (
    <div className="overflow-x-auto">
      <ExportCsv name="payroll-report" header={heads} rows={rows} />
      <table className="w-full text-left text-sm">
        <thead className="bg-wash">
          <tr>
            {heads.map((h) => (
              <th key={h} className={thClass}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row[0]} className="border-t border-line">
              {row.map((cell, i) => (
                <td key={i} className={tdClass}>
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 text-sm font-semibold">Total {total}</p>
    </div>
  );
}
