import { useState, type FormEvent } from "react";
import { useMe, useMyTicket, useMyTickets, useRaiseTicket, useReplyMine } from "../api/hooks";
import { buttonClass, Field, FormError, inputClass } from "../components/Form";
import { PageHeader, Pill, Select } from "../components/ui";

export const CATEGORIES = ["Payroll", "Leave", "Attendance", "Documents", "Equipment", "Other"];
export const TICKET_TONE = { open: "warn", in_progress: "warn", resolved: "good", closed: "soft" } as const;
export const STATUS_LABEL = { open: "Open", in_progress: "In progress", resolved: "Resolved", closed: "Closed" } as const;

function Thread({ id }: { id: string }) {
  const t = useMyTicket(id);
  const reply = useReplyMine(id);
  const [text, setText] = useState("");
  return (
    <div className="mt-3 space-y-2 border-l-2 border-line pl-4 text-sm">
      <p className="whitespace-pre-wrap">{t.data?.body}</p>
      {(t.data?.notes ?? []).map((n) => (
        <p key={n.id}>
          <span className="font-medium">{n.author}</span>
          <span className="block whitespace-pre-wrap text-ink-soft">{n.body}</span>
        </p>
      ))}
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (text.trim()) reply.mutate(text, { onSuccess: () => setText("") });
        }}
      >
        <input aria-label="Your reply" className={inputClass} value={text} onChange={(e) => setText(e.target.value)} />
        <button type="submit" className={buttonClass} disabled={!text.trim() || reply.isPending}>Reply</button>
      </form>
    </div>
  );
}

/** An employee's own questions to HR: raise one, follow it, reply. */
export function Help() {
  const { data: me } = useMe();
  const list = useMyTickets(!!me?.person_id);
  const raise = useRaiseTicket();
  const [form, setForm] = useState({ category: "Payroll", subject: "", body: "" });
  const [open, setOpen] = useState<string | null>(null);
  function submit(e: FormEvent) {
    e.preventDefault();
    raise.mutate(form, { onSuccess: () => setForm({ ...form, subject: "", body: "" }) });
  }
  if (!me?.person_id) return <p className="text-sm text-ink-soft">This login is not linked to an employee yet. Ask HR to link it.</p>;
  return (
    <div className="max-w-4xl">
      <PageHeader title="Help" subtitle="Ask HR a question or report a problem. You will see the answer here." />
      <div className="divide-y divide-line [&>section]:py-7 [&>section:first-child]:pt-0">
        <section>
          <h2 className="text-base font-semibold">Ask a question</h2>
          <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-3" noValidate>
            <Field label="About">
              <Select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                {CATEGORIES.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </Select>
            </Field>
            <div className="sm:col-span-2">
              <Field label="Subject"><input className={inputClass} value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} /></Field>
            </div>
            <div className="sm:col-span-3">
              <Field label="Details"><textarea rows={3} className={inputClass} value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} /></Field>
            </div>
            <div className="sm:col-span-3">
              <button type="submit" className={buttonClass} disabled={!form.subject.trim() || raise.isPending}>Send to HR</button>
            </div>
          </form>
          <FormError message={raise.error?.message} />
        </section>
        <section>
          <h2 className="text-base font-semibold">My questions</h2>
          {list.data?.length === 0 && <p className="mt-3 text-sm text-ink-soft">You have not asked anything yet.</p>}
          <ul className="mt-2 divide-y divide-line text-sm">
            {(list.data ?? []).map((t) => (
              <li key={t.id} className="py-3">
                <button type="button" className="flex w-full items-center justify-between gap-2 text-left" onClick={() => setOpen(open === t.id ? null : t.id)}>
                  <span>
                    <span className="font-medium">{t.subject}</span>
                    <span className="block text-ink-soft">{t.category}, {t.created_at.slice(0, 10)}</span>
                  </span>
                  <Pill tone={TICKET_TONE[t.status]}>{STATUS_LABEL[t.status]}</Pill>
                </button>
                {open === t.id && <Thread id={t.id} />}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
