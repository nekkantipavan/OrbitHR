import { Link, useParams } from "react-router-dom";
import { usePayslip } from "../api/hooks";
import { ghostButtonClass, Panel } from "../components/Form";
import { PageHeader } from "../components/ui";
import { monthName, rupees } from "../lib/money";

export function PayslipPage() {
  const { id = "" } = useParams();
  const slip = usePayslip(id);
  if (slip.isError)
    return (
      <p role="alert" className="text-sm">
        This payslip could not be opened.
      </p>
    );
  if (!slip.data) return <p className="text-sm">Loading</p>;
  const s = slip.data;
  const part = (kind: string) => s.lines.filter((l) => l.kind === kind);
  const warnings = s.snapshot.warnings ?? [];
  const unresolved = s.snapshot.unresolved_days ?? [];
  const Table = ({ rows }: { rows: typeof s.lines }) => (
    <ul className="divide-y divide-line text-sm tabular-nums">
      {rows.map((l) => (
        <li key={l.code} className="flex flex-wrap items-baseline justify-between gap-x-4 py-2">
          <span>
            <span className="font-medium">{l.name}</span> <span className="text-ink-soft">{l.basis}</span>
          </span>
          <span>{rupees(l.amount)}</span>
        </li>
      ))}
    </ul>
  );
  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <Link to={`/payroll/${s.run.id}`} className="text-sm text-ink-soft hover:text-ink hover:underline">
          Back to the run
        </Link>
        <PageHeader
          title={`Payslip for ${s.person.name}, ${monthName(s.run.month, s.run.year)}`}
          actions={
            s.run.status === "approved" ? (
              <a className={ghostButtonClass} href={`/api/v1/payslips/${s.id}/pdf`}>
                Download PDF
              </a>
            ) : undefined
          }
          subtitle={`${s.person.employee_code}, ${s.run.plant.name}. Paid ${s.paid_days} of ${s.days_in_month} days${s.lop_days !== "0.0" ? `, ${s.lop_days} unpaid` : ""}.`}
        />
      </div>
      {(warnings.length > 0 || unresolved.length > 0) && (
        <section role="status" className="rounded-panel border border-line bg-tint-sand p-5 text-sm">
          {warnings.map((w) => (
            <p key={w}>{w}</p>
          ))}
          {unresolved.length > 0 && <p>Unsettled days counted as unpaid: {unresolved.join(", ")}.</p>}
        </section>
      )}
      <Panel title="Earnings">
        <Table rows={part("earning")} />
        <p className="mt-2 text-right text-sm font-semibold tabular-nums">Gross {rupees(s.gross)}</p>
      </Panel>
      <Panel title="Deductions">
        {part("deduction").length === 0 ? <p className="text-sm text-ink-soft">None.</p> : <Table rows={part("deduction")} />}
        <p className="mt-2 text-right text-sm font-semibold tabular-nums">Total deductions {rupees(s.deductions)}</p>
      </Panel>
      <p className="rounded-panel bg-tint-mint px-6 py-4 text-right text-xl font-semibold tabular-nums">Net pay {rupees(s.net)}</p>
      {part("employer").length > 0 && (
        <Panel title="Paid by the employer on top">
          <Table rows={part("employer")} />
        </Panel>
      )}
    </div>
  );
}
