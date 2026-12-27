import { useState } from "react";
import { useAnswerTicket, useTicket, useTicketDesk, useUpdateTicket, useMe } from "../api/hooks";
import { buttonClass, inputClass } from "../components/Form";
import { PageHeader, Pill, Select, Tabs } from "../components/ui";
import { STATUS_LABEL, TICKET_TONE } from "./Help";

const FILTERS = [
  { id: "open", label: "Open" },
  { id: "in_progress", label: "In progress" },
  { id: "resolved", label: "Resolved" },
  { id: "", label: "All" },
];

function Case({ id, canManage }: { id: string; canManage: boolean }) {
  const t = useTicket(id);
  const update = useUpdateTicket(id);
  const answer = useAnswerTicket(id);
  const [text, setText] = useState("");
  const [internal, setInternal] = useState(false);
  return (
    <div className="mt-3 space-y-3 border-l-2 border-line pl-4 text-sm">
      <p className="whitespace-pre-wrap">{t.data?.body}</p>
      {(t.data?.notes ?? []).map((n) => (
        <p key={n.id}>
          <span className="font-medium">{n.author}</span> {n.internal && <Pill tone="soft">Internal</Pill>}
          <span className="block whitespace-pre-wrap text-ink-soft">{n.body}</span>
        </p>
      ))}
      {canManage && (
        <>
          <div className="flex flex-wrap gap-3">
            <label className="flex items-center gap-2">
              Status
              <Select aria-label="Status" value={t.data?.status ?? "open"} onChange={(e) => update.mutate({ status: e.target.value })}>
                {Object.entries(STATUS_LABEL).map(([v, l]) => (
                  <option key={v} value={v}>{l}</option>
                ))}
              </Select>
            </label>
            <label className="flex items-center gap-2">
              Priority
              <Select aria-label="Priority" value={t.data?.priority ?? "normal"} onChange={(e) => update.mutate({ priority: e.target.value })}>
                <option value="low">Low</option>
                <option value="normal">Normal</option>
                <option value="high">High</option>
              </Select>
            </label>
          </div>
          <form
            className="flex flex-wrap items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (text.trim()) answer.mutate({ body: text, internal }, { onSuccess: () => setText("") });
            }}
          >
            <input aria-label="Your answer" className={`${inputClass} flex-1`} value={text} onChange={(e) => setText(e.target.value)} />
            <label className="flex items-center gap-1"><input type="checkbox" checked={internal} onChange={(e) => setInternal(e.target.checked)} /> Internal note</label>
            <button type="submit" className={buttonClass} disabled={!text.trim() || answer.isPending}>Send</button>
          </form>
        </>
      )}
    </div>
  );
}

/** HR's desk for employee questions. */
export function Helpdesk() {
  const { data: me } = useMe();
  const [status, setStatus] = useState("open");
  const [open, setOpen] = useState<string | null>(null);
  const desk = useTicketDesk(status);
  return (
    <div className="max-w-5xl">
      <PageHeader title="Helpdesk" count={desk.data?.length} subtitle="Questions from employees. Newest first." />
      <Tabs tabs={FILTERS.map((f) => ({ key: f.id || "all", label: f.label }))} active={status || "all"} onChange={(v) => setStatus(v === "all" ? "" : v)} />
      {desk.data?.length === 0 && <p className="mt-4 text-sm text-ink-soft">Nothing here.</p>}
      <ul className="mt-2 divide-y divide-line text-sm">
        {(desk.data ?? []).map((t) => (
          <li key={t.id} className="py-3">
            <button type="button" className="flex w-full items-center justify-between gap-2 text-left" onClick={() => setOpen(open === t.id ? null : t.id)}>
              <span>
                <span className="font-medium">{t.subject}</span>
                <span className="block text-ink-soft">{t.person.name} ({t.person.employee_code}), {t.category}, {t.created_at.slice(0, 10)}</span>
              </span>
              <span className="flex gap-2">
                {t.priority === "high" && <Pill tone="warn">High</Pill>}
                <Pill tone={TICKET_TONE[t.status]}>{STATUS_LABEL[t.status]}</Pill>
              </span>
            </button>
            {open === t.id && <Case id={t.id} canManage={!!me?.permissions.includes("helpdesk.manage")} />}
          </li>
        ))}
      </ul>
    </div>
  );
}
