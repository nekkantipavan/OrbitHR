import { Link, useParams } from "react-router-dom";
import { usePayslip } from "../api/hooks";
import { Panel } from "../components/Form";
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
    <div className="max-w-3xl space-y-4">
      <Link to={`/payroll/${s.run.id}`} className="text-sm text-action underline">
        Back to the run
      </Link>
      <h1 className="text-xl font-bold tracking-tight">
        Payslip for {s.person.name}, {monthName(s.run.month, s.run.year)}
      </h1>
      <p className="text-sm text-ink-soft">
        {s.person.employee_code}, {s.run.plant.name}. Paid {s.paid_days} of {s.days_in_month} days
        {s.lop_days !== "0.0" ? `, ${s.lop_days} unpaid` : ""}.
      </p>
      {(warnings.length > 0 || unresolved.length > 0) && (
        <section role="status" className="rounded-panel border border-line bg-surface p-4 text-sm">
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
      <p className="text-right text-lg font-bold tabular-nums">Net pay {rupees(s.net)}</p>
      {part("employer").length > 0 && (
        <Panel title="Paid by the employer on top">
          <Table rows={part("employer")} />
        </Panel>
      )}
    </div>
  );
}
