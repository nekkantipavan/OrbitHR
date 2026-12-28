import { useEffect } from "react";
import { Link } from "react-router-dom";
import { useMarkUpdatesSeen, useMe, useMyUpdates } from "../api/hooks";
import { PageHeader, Pill } from "../components/ui";

const LABEL = { leave: "Leave", expense: "Expense", ticket: "Help", payslip: "Payslip", notice: "Notice" } as const;

/** What happened to your own requests, tickets, payslips and notices in the last 30 days. */
export function Updates() {
  const { data: me } = useMe();
  const updates = useMyUpdates(!!me?.person_id);
  const seen = useMarkUpdatesSeen();
  const unread = updates.data?.unread ?? 0;
  useEffect(() => {
    if (unread > 0 && !seen.isPending) {
      const id = setTimeout(() => seen.mutate(), 3000);
      return () => clearTimeout(id);
    }
  }, [unread]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!me?.person_id) return <p className="text-sm text-ink-soft">This login is not linked to an employee yet. Ask HR to link it.</p>;
  const items = updates.data?.items ?? [];
  return (
    <div className="max-w-3xl">
      <PageHeader title="My updates" subtitle="The last 30 days: decisions on your requests, answers from HR, new payslips and notices." />
      {items.length === 0 && <p className="text-sm text-ink-soft">Nothing new.</p>}
      <ul className="divide-y divide-line text-sm">
        {items.map((i, n) => (
          <li key={n} className="flex items-start justify-between gap-3 py-3">
            <span>
              <Link to={i.link} className="font-medium hover:underline">{i.text}</Link>
              <span className="block text-ink-soft">{i.at.slice(0, 10)}</span>
            </span>
            <Pill tone="soft">{LABEL[i.kind]}</Pill>
          </li>
        ))}
      </ul>
    </div>
  );
}
