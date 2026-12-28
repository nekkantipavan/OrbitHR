import { Banknote, Calculator, Users } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useApproveRun, useBankAdvice, useBuildRun, useMe, usePayrollRun, useReturnFiles, useRunCheck, useVariance } from "../api/hooks";
import { buttonClass, FormError, ghostButtonClass, Panel } from "../components/Form";
import { ExportCsv } from "../components/ExportCsv";
import { PageHeader, Pill, StatCard, tdClass, thClass } from "../components/ui";
import { monthName, rupees } from "../lib/money";

const RULE_NAME: Record<string, string> = { pf: "Provident Fund", esi: "ESI", pt: "Professional Tax" };

export function PayrollRunPage() {
  const { id = "" } = useParams();
  const { data: me } = useMe();
  const can = (p: string) => me?.permissions.includes(p) ?? false;
  const run = usePayrollRun(id);
  const returns = useReturnFiles(id, run.data?.status === "approved" && can("people.sensitive.view"));
  const bank = useBankAdvice(id, run.data?.status === "approved" && can("people.sensitive.view"));
  const variance = useVariance(id, Boolean(run.data?.generated_at));
  const check = useRunCheck(id, run.data?.status === "draft");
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
    <div className="space-y-5">
      <div>
        <Link to="/payroll" className="text-sm text-ink-soft hover:text-ink hover:underline">
          All payroll runs
        </Link>
        <PageHeader
          title={`${monthName(r.month, r.year)}, ${r.plant.name}`}
          subtitle={r.status === "approved" ? "Approved. This run is final." : "Draft. Build it, check it, then someone else approves it."}
          actions={
            <>
              {r.status === "approved" && r.payslips.length > 0 && (
                <a className={ghostButtonClass} href={`/api/v1/payroll-runs/${r.id}/payslips.pdf`}>
                  Download all payslips (PDF)
                </a>
              )}
              <Pill tone={r.status === "approved" ? "good" : "warn"}>{r.status === "approved" ? "Approved" : "Draft"}</Pill>
            </>
          }
        />
      </div>

      {r.payslips.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-3">
          <StatCard index={1} icon={Users} title="Payslips" hint="People paid in this run" tint="blue" value={r.payslips.length} unit="people" />
          <StatCard index={2} icon={Banknote} title="Total gross" hint="Before deductions" tint="mint" value={s.gross ? rupees(s.gross) : "–"} />
          <StatCard index={3} icon={Calculator} title="Total net pay" hint="What is paid out" tint="lilac" value={s.net ? rupees(s.net) : "–"} />
        </div>
      )}

      {r.status === "draft" && check.data && (
        <Panel title="Before you build">
          {check.data.issues.length === 0 ? (
            <p role="status" className="text-sm">Nothing to fix for {check.data.employees} people.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {check.data.issues.map((i) => (
                <li key={i.code}>
                  <Pill tone={i.level === "stop" ? "warn" : "soft"}>{i.level === "stop" ? "Fix first" : "Check"}</Pill>{" "}
                  {i.text}
                  {i.people.length > 0 && <span className="block text-ink-soft">{i.people.join(", ")}</span>}
                </li>
              ))}
            </ul>
          )}
        </Panel>
      )}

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

      {!!(s.no_salary?.length || s.missing_rules?.length || s.unresolved) && (
        <section role="status" className="rounded-panel border border-line bg-tint-sand p-5 text-sm">
          {!!s.no_salary?.length && <p>No salary is set for: {s.no_salary.join(", ")}. They have no payslip.</p>}
          {!!s.missing_rules?.length && (
            <p>No rule is in force this month for: {s.missing_rules.map((k) => RULE_NAME[k] ?? k).join(", ")}.</p>
          )}
          {!!s.unresolved && <p>{s.unresolved} people have unsettled days counted as unpaid.</p>}
        </section>
      )}

      {variance.data?.previous && (
        <Panel title={`Changes since ${monthName(variance.data.previous.month, variance.data.previous.year)}`}>
          {variance.data.rows.length === 0 ? (
            <p className="text-sm text-ink-soft">Everyone's net pay is the same.</p>
          ) : (
            <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-wash">
                <tr>
                  <th className={thClass}>Employee</th>
                  <th className={thClass}>Before</th>
                  <th className={thClass}>Now</th>
                  <th className={thClass}>Change</th>
                </tr>
              </thead>
              <tbody>
                {variance.data.rows.map((x) => (
                  <tr key={x.employee_code} className="border-t border-line">
                    <td className={tdClass}>
                      {x.employee_code} {x.name}
                    </td>
                    <td className={tdClass}>{rupees(x.before)}</td>
                    <td className={tdClass}>{rupees(x.now)}</td>
                    <td className={tdClass}>{rupees(x.change)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
        </Panel>
      )}

      {r.status === "approved" && bank.data && (
        <Panel title="Bank transfer file">
          <p className="text-sm">
            {bank.data.count} {bank.data.count === 1 ? "person" : "people"} to pay, {rupees(bank.data.total)} in total.
          </p>
          {bank.data.skipped.length > 0 && (
            <ul className="mt-2 list-disc pl-5 text-sm text-ink-soft">
              {bank.data.skipped.map((x) => (
                <li key={x.employee_code}>
                  {x.employee_code}: {x.reason}, so left out of the file.
                </li>
              ))}
            </ul>
          )}
          {bank.data.count > 0 && (
            <a className={`${ghostButtonClass} mt-3`} href={`/api/v1/payroll-runs/${r.id}/bank-advice.csv`}>
              Download bank file (CSV)
            </a>
          )}
        </Panel>
      )}

      {r.status === "approved" && returns.data && (
        <Panel title="PF and ESI return files">
          {(
            [
              ["Provident Fund (ECR text file)", returns.data.pf, "pf-ecr.txt"],
              ["ESI contribution (CSV)", returns.data.esi, "esi-return.csv"],
            ] as const
          ).map(([label, part, file]) => (
            <div key={file} className="py-2 text-sm">
              <p>
                {label}: {part.count} {part.count === 1 ? "person" : "people"}.
              </p>
              {part.skipped.map((x) => (
                <p key={x.employee_code} className="text-ink-soft">
                  {x.employee_code}: {x.reason}, so left out.
                </p>
              ))}
              {part.count > 0 && (
                <a className={`${ghostButtonClass} mt-2`} href={`/api/v1/payroll-runs/${r.id}/${file}`}>
                  Download {file}
                </a>
              )}
            </div>
          ))}
          <p className="mt-2 text-xs text-ink-soft">
            Generic layouts. Check them against the EPFO and ESIC portal templates before uploading.
          </p>
        </Panel>
      )}

      <Panel title={`Payslips (${r.payslips.length})`}>
        {r.payslips.length === 0 ? (
          <p className="text-sm text-ink-soft">Nothing built yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <ExportCsv
              name={`payroll-${r.year}-${String(r.month).padStart(2, "0")}`}
              header={["Employee code", "Name", "Paid days", "Gross", "Deductions", "Net pay"]}
              rows={r.payslips.map((p) => [p.person.employee_code, p.person.name, p.paid_days, p.gross, p.deductions, p.net])}
            />
            <table className="w-full min-w-[40rem] text-left text-sm tabular-nums">
              <thead className="bg-wash">
                <tr>
                  <th className={thClass}>Employee</th>
                  <th className={thClass}>Paid days</th>
                  <th className={`${thClass} text-right`}>Gross</th>
                  <th className={`${thClass} text-right`}>Deductions</th>
                  <th className={`${thClass} text-right`}>Net pay</th>
                  <th className={thClass} />
                </tr>
              </thead>
              <tbody>
                {r.payslips.map((p) => (
                  <tr key={p.id} className="border-t border-line hover:bg-wash/70">
                    <td className={tdClass}>
                      <span className="font-semibold">{p.person.name}</span> <span className="text-ink-soft">{p.person.employee_code}</span>
                    </td>
                    <td className={tdClass}>{p.paid_days}</td>
                    <td className={`${tdClass} text-right`}>{rupees(p.gross)}</td>
                    <td className={`${tdClass} text-right`}>{rupees(p.deductions)}</td>
                    <td className={`${tdClass} text-right font-semibold`}>{rupees(p.net)}</td>
                    <td className={`${tdClass} text-right`}>
                      <Link to={`/payroll/payslips/${p.id}`} className="underline">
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
