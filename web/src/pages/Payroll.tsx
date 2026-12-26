import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useCreateRun, useMe, usePayrollRuns } from "../api/hooks";
import { buttonClass, Field, FormError, inputClass, Panel } from "../components/Form";
import { PlantSelect, usePlantChoice } from "../components/PlantSelect";
import { monthName } from "../lib/money";

function lastMonth(): string {
  const d = new Date();
  d.setDate(1);
  d.setMonth(d.getMonth() - 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

export function Payroll() {
  const { data: me } = useMe();
  const canManage = me?.permissions.includes("payroll.manage") ?? false;
  const runs = usePayrollRuns();
  if (runs.isError)
    return (
      <p role="alert" className="text-sm">
        You do not have permission to view payroll.
      </p>
    );
  return (
    <div className="max-w-3xl space-y-4">
      <h1 className="text-xl font-bold tracking-tight">Payroll</h1>
      {canManage && <NewRun />}
      <Panel title="Payroll runs">
        {runs.data?.length === 0 && <p className="text-sm text-ink-soft">No payroll runs yet.</p>}
        <ul className="divide-y divide-line text-sm">
          {runs.data?.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2">
              <Link to={`/payroll/${r.id}`} className="font-medium text-action underline">
                {monthName(r.month, r.year)}, {r.plant.name}
              </Link>
              <span className="text-ink-soft">
                {r.status === "approved" ? "Approved" : r.generated_at ? "Built, waiting for approval" : "Not built yet"}
              </span>
              {r.summary.payslips !== undefined && <span className="text-ink-soft">{r.summary.payslips} payslips</span>}
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}

function NewRun() {
  const { plant, setPlant, plants } = usePlantChoice();
  const [month, setMonth] = useState(lastMonth());
  const create = useCreateRun();
  function submit(e: FormEvent) {
    e.preventDefault();
    const [year, m] = month.split("-").map(Number);
    if (year && m && plant) create.mutate({ year, month: m, plant });
  }
  return (
    <Panel title="New payroll run">
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3" noValidate>
        <PlantSelect plant={plant} setPlant={setPlant} plants={plants} />
        <Field label="Month">
          <input type="month" className={inputClass} value={month} onChange={(e) => setMonth(e.target.value)} />
        </Field>
        <button type="submit" className={buttonClass} disabled={create.isPending}>
          Create run
        </button>
      </form>
      <FormError message={create.error?.message} />
    </Panel>
  );
}
