import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useApproveRun, useBuildRun, useMe, usePayrollRun } from "../api/hooks";
import { buttonClass, FormError, Panel } from "../components/Form";
import { monthName, rupees } from "../lib/money";

const RULE_NAME: Record<string, string> = { pf: "Provident Fund", esi: "ESI", pt: "Professional Tax" };

export function PayrollRunPage() {
  const { id = "" } = useParams();
  const { data: me } = useMe();
  const can = (p: string) => me?.permissions.includes(p) ?? false;
  const run = usePayrollRun(id);
  const build = useBuildRun(id);
  const approve = useApproveRun(id);
  const [allow, setAllow] = useState(false);

  if (run.isError)
    return (
      <p role="alert" className="text-sm">
        This payroll run could not be opened.
      </p>
    );
  if (!run.data) return <p className="text-sm">Loading</p>;
  const r = run.data;
  const mine = r.created_by_id === me?.id || r.generated_by_id === me?.id;
  const s = r.summary;

  return (
    <div className="max-w-4xl space-y-4">
      <Link to="/payroll" className="text-sm text-action underline">
        All payroll runs
      </Link>
      <h1 className="text-xl font-bold tracking-tight">
        {monthName(r.month, r.year)}, {r.plant.name}
      </h1>
      <p className="text-sm text-ink-soft">
        {r.status === "approved" ? "Approved. This run is final." : "Draft. Build it, check it, then someone else approves it."}
      </p>

      {r.status === "draft" && can("payroll.manage") && (
        <Panel title="Build payslips">
          <p className="mb-3 text-sm text-ink-soft">
            Pay is worked out from attendance, leave and each person's salary. A day with a missing punch or no record stops
            the run until it is fixed in attendance.
          </p>
          <label className="mb-3 flex items-center gap-2 text-sm">
            <input type="checkbox" checked={allow} onChange={(e) => setAllow(e.target.checked)} />
            Accept unsettled days as unpaid
          </label>
          <button type="button" className={buttonClass} disabled={build.isPending} onClick={() => build.mutate(allow)}>
            {r.generated_at ? "Build again" : "Build payslips"}
          </button>
          <FormError message={build.error?.message} />
        </Panel>
      )}

      {(s.no_salary?.length || s.missing_rules?.length || s.unresolved) && (
        <section role="status" className="rounded-panel border border-line bg-surface p-4 text-sm">
          {!!s.no_salary?.length && <p>No salary is set for: {s.no_salary.join(", ")}. They have no payslip.</p>}
          {!!s.missing_rules?.length && (
            <p>No rule is in force this month for: {s.missing_rules.map((k) => RULE_NAME[k] ?? k).join(", ")}.</p>
          )}
          {!!s.unresolved && <p>{s.unresolved} people have unsettled days counted as unpaid.</p>}
        </section>
      )}

      <Panel title={`Payslips (${r.payslips.length})`}>
        {r.payslips.length === 0 ? (
          <p className="text-sm text-ink-soft">Nothing built yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm tabular-nums">
              <thead className="text-ink-soft">
                <tr>
                  <th className="py-2 pr-3 font-medium">Employee</th>
                  <th className="px-3 font-medium">Paid days</th>
                  <th className="px-3 text-right font-medium">Gross</th>
                  <th className="px-3 text-right font-medium">Deductions</th>
                  <th className="px-3 text-right font-medium">Net pay</th>
                  <th />
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {r.payslips.map((p) => (
                  <tr key={p.id}>
                    <td className="py-2 pr-3">
                      {p.person.name} <span className="text-ink-soft">{p.person.employee_code}</span>
                    </td>
                    <td className="px-3">{p.paid_days}</td>
                    <td className="px-3 text-right">{rupees(p.gross)}</td>
                    <td className="px-3 text-right">{rupees(p.deductions)}</td>
                    <td className="px-3 text-right font-medium">{rupees(p.net)}</td>
                    <td className="pl-3">
                      <Link to={`/payroll/payslips/${p.id}`} className="text-action underline">
                        Payslip {p.person.employee_code}
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {s.gross && (
              <p className="mt-3 text-sm">
                Total gross {rupees(s.gross)}, total net pay {rupees(s.net)}.
              </p>
            )}
          </div>
        )}
      </Panel>

      {r.status === "draft" && can("payroll.approve") && r.payslips.length > 0 && (
        <Panel title="Approve">
          {mine ? (
            <p className="text-sm text-ink-soft">You prepared this run, so someone else has to approve it.</p>
          ) : (
            <button type="button" className={buttonClass} disabled={approve.isPending} onClick={() => approve.mutate()}>
              Approve run
            </button>
          )}
          <FormError message={approve.error?.message} />
        </Panel>
      )}
    </div>
  );
}
