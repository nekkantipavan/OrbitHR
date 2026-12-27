import { useState, type FormEvent } from "react";
import { useAskLeave, useMe, useMyLeave } from "../api/hooks";
import { buttonClass, Field, FormError, inputClass } from "../components/Form";
import { PageHeader, Pill, Select } from "../components/ui";

const TONE = { pending: "warn", approved: "good", rejected: "soft", cancelled: "soft" } as const;
const EMPTY = { leave_type: "", start_date: "", end_date: "", reason: "" };

/** An employee's own leave: what is left, what they asked for, and a form to ask. */
export function MyLeave() {
  const { data: me } = useMe();
  const data = useMyLeave(!!me?.person_id);
  const ask = useAskLeave();
  const [form, setForm] = useState(EMPTY);
  const set = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm({ ...form, [k]: e.target.value });
  function submit(e: FormEvent) {
    e.preventDefault();
    ask.mutate({ ...form, end_date: form.end_date || form.start_date }, { onSuccess: () => setForm(EMPTY) });
  }
  if (!me?.person_id) return <p className="text-sm text-ink-soft">This login is not linked to an employee yet. Ask HR to link it.</p>;
  return (
    <div className="max-w-5xl">
      <PageHeader title="My leave" subtitle="What you have left, and what you have asked for. Someone else approves each request." />
      <div className="divide-y divide-line [&>section]:py-7 [&>section:first-child]:pt-0">
        <section>
          <h2 className="text-base font-semibold">Balance</h2>
          <ul className="mt-3 grid gap-3 text-sm sm:grid-cols-3">
            {(data.data?.balances ?? []).map((b) => (
              <li key={b.leave_type.id} className="rounded-panel border border-line p-4">
                <span className="block text-ink-soft">{b.leave_type.name}</span>
                <span className="mt-1 block text-xl font-semibold">{b.remaining ?? "No limit"}</span>
                <span className="text-ink-soft">{b.used} taken, {b.pending} waiting</span>
              </li>
            ))}
          </ul>
        </section>
        <section>
          <h2 className="text-base font-semibold">Ask for leave</h2>
          <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-4" noValidate>
            <Field label="Leave type">
              <Select value={form.leave_type} onChange={set("leave_type")}>
                <option value="">Choose</option>
                {(data.data?.types ?? []).map((t) => (
                  <option key={t.id} value={t.id}>{t.name}</option>
                ))}
              </Select>
            </Field>
            <Field label="From"><input type="date" className={inputClass} value={form.start_date} onChange={set("start_date")} /></Field>
            <Field label="To"><input type="date" className={inputClass} value={form.end_date} onChange={set("end_date")} /></Field>
            <Field label="Reason"><input className={inputClass} value={form.reason} onChange={set("reason")} /></Field>
            <div className="sm:col-span-4">
              <button type="submit" className={buttonClass} disabled={!form.leave_type || !form.start_date || ask.isPending}>Ask for leave</button>
            </div>
          </form>
          <FormError message={ask.error?.message} />
        </section>
        <section>
          <h2 className="text-base font-semibold">My requests</h2>
          {data.data?.requests.length === 0 && <p className="mt-3 text-sm text-ink-soft">You have not asked for leave yet.</p>}
          <ul className="mt-2 divide-y divide-line text-sm">
            {(data.data?.requests ?? []).map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                <span>
                  <span className="font-medium">{r.leave_type.name}</span>, {r.start_date}
                  {r.end_date !== r.start_date && ` to ${r.end_date}`}, {r.days} days
                  {r.reason && <span className="block text-ink-soft">{r.reason}</span>}
                </span>
                <Pill tone={TONE[r.status as keyof typeof TONE] ?? "soft"}>{r.status}</Pill>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
