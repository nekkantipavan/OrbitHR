import { Link } from "react-router-dom";
import { useApprovals } from "../api/hooks";
import { FormError, Panel } from "../components/Form";
import { PageHeader, Pill } from "../components/ui";

const KIND: Record<string, string> = { resignation: "Resignation", leave: "Leave", attendance: "Attendance", expense: "Expense", payroll: "Payroll" };

export function Approvals() {
  const approvals = useApprovals();
  return (
    <div className="max-w-4xl space-y-5">
      <PageHeader title="Approvals" subtitle="What is waiting for you to decide." />
      <Panel title={approvals.data ? `${approvals.data.count} waiting` : "Waiting"}>
        <FormError message={approvals.error?.message} />
        {approvals.data?.count === 0 && <p className="text-sm text-ink-soft">Nothing is waiting for you.</p>}
        <ul className="divide-y divide-line text-sm">
          {(approvals.data?.items ?? []).map((x) => (
            <li key={x.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <span className="flex items-center gap-3">
                <Pill>{KIND[x.kind] ?? x.kind}</Pill>
                <span>
                  <span className="font-medium">{x.who}</span>
                  <span className="block text-ink-soft">{x.summary}</span>
                </span>
              </span>
              <Link to={x.link} className="underline">
                Open<span className="sr-only"> {x.summary}</span>
              </Link>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}
