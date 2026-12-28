import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { useMe } from "../api/hooks";
import type { PayslipDetail } from "../api/types";
import { ghostButtonClass } from "../components/Form";
import { TaxStatement } from "../components/TaxStatement";
import { PageHeader } from "../components/ui";
import { monthName, rupees } from "../lib/money";

/** An employee's own payslips. Only approved months appear. */
export function MyPayslips() {
  const { data: me } = useMe();
  const slips = useQuery({ queryKey: ["my-payslips"], enabled: !!me?.person_id, queryFn: () => api<PayslipDetail[]>("/me/payslips") });
  if (!me?.person_id) return <p className="text-sm text-ink-soft">This login is not linked to an employee yet. Ask HR to link it.</p>;
  return (
    <div className="max-w-3xl">
      <PageHeader title="My payslips" subtitle="Each month appears here once payroll is approved." />
      {slips.isError && <p role="alert" className="text-sm">Your payslips could not be loaded.</p>}
      {slips.data?.length === 0 && <p className="text-sm text-ink-soft">No payslips yet.</p>}
      <ul className="space-y-3">
        {(slips.data ?? []).map((s) => (
          <li key={s.id} className="rounded-panel border border-line bg-surface p-4 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="font-semibold">{monthName(s.run.month, s.run.year)}</span>
              <span className="tabular-nums">Net pay {rupees(s.net)}</span>
              <a className={ghostButtonClass} href={`/api/v1/me/payslips/${s.id}/pdf`}>
                Download PDF
              </a>
            </div>
            <details className="mt-2">
              <summary className="cursor-pointer text-ink-soft">Details</summary>
              <ul className="mt-2 divide-y divide-line tabular-nums">
                {s.lines.map((l) => (
                  <li key={l.code} className="flex justify-between gap-4 py-1">
                    <span>
                      {l.name}
                      {l.kind === "deduction" ? " (deducted)" : l.kind === "employer" ? " (paid by employer)" : ""}
                    </span>
                    <span>{rupees(l.amount)}</span>
                  </li>
                ))}
              </ul>
            </details>
          </li>
        ))}
      </ul>
      <div className="mt-8 border-t border-line pt-6">
        <TaxStatement path="/me/tax-statement" />
      </div>
    </div>
  );
}
