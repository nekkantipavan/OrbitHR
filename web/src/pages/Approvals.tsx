import { Link } from "react-router-dom";
import { useApprovalPolicies, useApprovals, useMe, useSetApprovalPolicy } from "../api/hooks";
import { FormError, Panel, inputClass } from "../components/Form";
import { PageHeader, Pill } from "../components/ui";

const KIND: Record<string, string> = { resignation: "Resignation", document: "Document", leave: "Leave", attendance: "Attendance", expense: "Expense", payroll: "Payroll" };

function PolicyPanel() {
  const policies = useApprovalPolicies(true);
  const save = useSetApprovalPolicy();
  return (
    <Panel title="How long a request may wait">
      <p className="mb-3 text-sm text-ink-soft">After this many days a waiting request is marked overdue and moves to the top. Leave empty for no limit.</p>
      <FormError message={save.error?.message} />
      <ul className="divide-y divide-line text-sm">
        {(policies.data ?? []).map((p) => (
          <li key={p.kind} className="flex items-center justify-between gap-3 py-2">
            <label htmlFor={`sla-${p.kind}`}>{KIND[p.kind] ?? p.kind}</label>
            <span className="flex items-center gap-2">
              <input
                id={`sla-${p.kind}`}
                type="number"
                min={1}
                max={60}
                className={`${inputClass} w-20 py-1`}
                defaultValue={p.sla_days ?? ""}
                onBlur={(e) => {
                  const v = e.target.value === "" ? null : Number(e.target.value);
                  if (v !== p.sla_days) save.mutate({ kind: p.kind, sla_days: v });
                }}
              />
              days
            </span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export function Approvals() {
  const approvals = useApprovals();
  const me = useMe().data;
  const canSet = me?.permissions.includes("access.manage") ?? false;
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
                {x.overdue && <Pill tone="danger">Overdue</Pill>}
                <span>
                  <span className="font-medium">{x.who}</span>
                  <span className="block text-ink-soft">
                    {x.summary}, waiting {x.waiting_days} {x.waiting_days === 1 ? "day" : "days"}
                  </span>
                </span>
              </span>
              <Link to={x.link} className="underline">
                Open<span className="sr-only"> {x.summary}</span>
              </Link>
            </li>
          ))}
        </ul>
      </Panel>
      {canSet && <PolicyPanel />}
    </div>
  );
}
