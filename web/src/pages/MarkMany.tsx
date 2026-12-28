import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "../api/client";
import { useMe, usePeople } from "../api/hooks";
import { AttendanceTabs } from "../components/AttendanceTabs";
import { buttonClass, Field, FormError, inputClass } from "../components/Form";
import { PageHeader, SearchBox } from "../components/ui";
import { isoDate } from "../lib/shift";

type Result = { created: number; skipped: { person: string; reason: string }[] };

/** One start and end time for many people on one day. It raises corrections; someone else approves them. */
export function MarkMany() {
  const { data: me } = useMe();
  const [search, setSearch] = useState("");
  const people = usePeople(search, 1, { status: "active" });
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [form, setForm] = useState({ date: isoDate(new Date()), in_time: "09:00", out_time: "17:00", reason: "" });
  const send = useMutation({
    mutationFn: () => api<Result>("/regularisations/bulk", { method: "POST", body: { ...form, people: [...picked] } }),
    onSuccess: () => setPicked(new Set()),
  });
  const rows = people.data?.results ?? [];
  const toggle = (id: string) => {
    const next = new Set(picked);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setPicked(next);
  };
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });
  if (!me?.permissions.includes("attendance.regularise")) return <p role="alert" className="text-sm">You do not have permission to raise attendance corrections.</p>;
  return (
    <div>
      <PageHeader title="Attendance" subtitle="Mark and review the day, see each person's month, and run reports by date range." />
      <AttendanceTabs />
      <div className="max-w-4xl space-y-5">
        <form
          className="grid gap-3 sm:grid-cols-4"
          onSubmit={(e) => {
            e.preventDefault();
            send.mutate();
          }}
          noValidate
        >
          <Field label="Day"><input type="date" className={inputClass} value={form.date} onChange={set("date")} /></Field>
          <Field label="In"><input type="time" className={inputClass} value={form.in_time} onChange={set("in_time")} /></Field>
          <Field label="Out"><input type="time" className={inputClass} value={form.out_time} onChange={set("out_time")} /></Field>
          <Field label="Reason"><input className={inputClass} value={form.reason} onChange={set("reason")} placeholder="Device down" /></Field>
          <div className="sm:col-span-4">
            <button type="submit" className={buttonClass} disabled={picked.size === 0 || !form.reason.trim() || send.isPending}>
              Send {picked.size} for approval
            </button>
          </div>
        </form>
        <FormError message={send.error?.message} />
        {send.data && (
          <p role="status" className="text-sm">
            {send.data.created} sent for approval{send.data.skipped.length > 0 && `, ${send.data.skipped.length} skipped (${send.data.skipped[0].reason})`}.
          </p>
        )}
        <SearchBox label="Search employees" placeholder="Search by name or employee code" value={search} onChange={setSearch} />
        <div className="flex items-center gap-3 text-sm">
          <button
            type="button"
            className="underline"
            onClick={() => setPicked(new Set([...picked, ...rows.map((p) => p.id)]))}
          >
            Select everyone shown
          </button>
          <button type="button" className="underline" onClick={() => setPicked(new Set())}>Clear</button>
        </div>
        <ul className="divide-y divide-line text-sm">
          {rows.map((p) => (
            <li key={p.id} className="py-2">
              <label className="flex items-center gap-3">
                <input type="checkbox" checked={picked.has(p.id)} onChange={() => toggle(p.id)} />
                <span className="font-medium">{p.full_name}</span>
                <span className="text-ink-soft">{p.employee_code}{p.current_job?.department ? `, ${p.current_job.department}` : ""}</span>
              </label>
            </li>
          ))}
        </ul>
        {people.data && people.data.count > rows.length && (
          <p className="text-sm text-ink-soft">Showing the first {rows.length} of {people.data.count}. Search to narrow the list.</p>
        )}
      </div>
    </div>
  );
}
