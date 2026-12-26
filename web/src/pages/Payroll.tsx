import { useState, type FormEvent } from "react";
import { ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";
import { useCreateRun, useMe, usePayrollRuns } from "../api/hooks";
import { buttonClass, Field, FormError, inputClass, Panel } from "../components/Form";
import { PlantSelect, usePlantChoice } from "../components/PlantSelect";
import { PageHeader, Pill, tdClass, thClass } from "../components/ui";
import { monthName, rupees } from "../lib/money";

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
    <div>
      <PageHeader
        title="Payroll"
        count={runs.data?.length}
        subtitle="One run per plant and month: build payslips from attendance and salaries, then someone else approves."
        onRefresh={() => runs.refetch()}
      />
      {canManage && <NewRun />}
      <div className="mt-5 overflow-x-auto rounded-panel border border-line bg-surface">
        <table className="w-full min-w-[40rem] text-left text-sm">
          <thead className="bg-wash">
            <tr>
              <th className={thClass}>Run</th>
              <th className={thClass}>Status</th>
              <th className={`${thClass} text-right`}>Payslips</th>
              <th className={`${thClass} text-right`}>Gross</th>
              <th className={`${thClass} text-right`}>Net pay</th>
              <th className={thClass}>
                <span className="sr-only">Open</span>
              </th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {runs.data?.map((r) => (
              <tr key={r.id} className="border-t border-line hover:bg-wash/70">
                <td className={tdClass}>
                  <Link to={`/payroll/${r.id}`} className="whitespace-nowrap font-semibold hover:underline">
                    {monthName(r.month, r.year)}, {r.plant.name}
                  </Link>
                </td>
                <td className={tdClass}>
                  <Pill tone={r.status === "approved" ? "good" : r.generated_at ? "warn" : "soft"}>
                    {r.status === "approved" ? "Approved" : r.generated_at ? "Built, waiting for approval" : "Not built yet"}
                  </Pill>
                </td>
                <td className={`${tdClass} text-right`}>{r.summary.payslips ?? "–"}</td>
                <td className={`${tdClass} text-right`}>{r.summary.gross ? rupees(r.summary.gross) : "–"}</td>
                <td className={`${tdClass} text-right`}>{r.summary.net ? rupees(r.summary.net) : "–"}</td>
                <td className={`${tdClass} text-right`}>
                  <Link to={`/payroll/${r.id}`} aria-label={`Open ${monthName(r.month, r.year)}, ${r.plant.name}`} className="inline-grid size-9 place-items-center rounded-full border border-line hover:bg-wash">
                    <ChevronRight size={16} aria-hidden />
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {runs.data?.length === 0 && <p className="px-4 py-8 text-sm text-ink-soft">No payroll runs yet.</p>}
      </div>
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
