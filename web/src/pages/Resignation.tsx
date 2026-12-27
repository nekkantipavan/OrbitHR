import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import { useMe } from "../api/hooks";
import { buttonClass, Field, FormError, ghostButtonClass, inputClass, Panel } from "../components/Form";
import { PageHeader, Pill } from "../components/ui";

type Row = {
  id: string;
  person: { id: string; employee_code: string; name: string };
  last_working_day: string;
  reason: string;
  status: "pending" | "approved" | "rejected" | "withdrawn";
  decision_note: string;
};
const TONE = { pending: "warn", approved: "good", rejected: "soft", withdrawn: "soft" } as const;

function useRefresh() {
  const client = useQueryClient();
  return () => client.invalidateQueries();
}

/** An employee asks to leave. */
export function MyResignation() {
  const { data: me } = useMe();
  const refresh = useRefresh();
  const mine = useQuery({ queryKey: ["my-resignation"], enabled: !!me?.person_id, queryFn: () => api<{ latest: Row | null }>("/me/resignation") });
  const [day, setDay] = useState("");
  const [reason, setReason] = useState("");
  const ask = useMutation({ mutationFn: () => api("/me/resignation", { method: "POST", body: { last_working_day: day, reason } }), onSuccess: refresh });
  const withdraw = useMutation({ mutationFn: () => api("/me/resignation/withdraw", { method: "POST" }), onSuccess: refresh });
  if (!me?.person_id) return <p className="text-sm text-ink-soft">This login is not linked to an employee yet. Ask HR to link it.</p>;
  const row = mine.data?.latest;
  const open = row?.status === "pending" || row?.status === "approved";
  function submit(e: FormEvent) {
    e.preventDefault();
    ask.mutate();
  }
  return (
    <div className="max-w-3xl space-y-5">
      <PageHeader title="Resign" subtitle="Tell HR the day you want to leave. Someone decides it, and you can withdraw while it waits." />
      {row && (
        <Panel title="Your request">
          <p className="text-sm">
            Last working day {row.last_working_day} <Pill tone={TONE[row.status]}>{row.status}</Pill>
          </p>
          {row.decision_note && <p className="mt-1 text-sm text-ink-soft">{row.decision_note}</p>}
          {row.status === "pending" && (
            <button type="button" className={`${ghostButtonClass} mt-3`} disabled={withdraw.isPending} onClick={() => withdraw.mutate()}>
              Withdraw
            </button>
          )}
        </Panel>
      )}
      {!open && (
        <Panel title="Send a resignation">
          <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2" noValidate>
            <Field label="Last working day">
              <input type="date" className={inputClass} value={day} onChange={(e) => setDay(e.target.value)} />
            </Field>
            <Field label="Reason">
              <input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} />
            </Field>
            <div className="sm:col-span-2">
              <button type="submit" className={buttonClass} disabled={!day || ask.isPending}>
                Send resignation
              </button>
            </div>
          </form>
        </Panel>
      )}
      <FormError message={ask.error?.message ?? withdraw.error?.message} />
    </div>
  );
}

function Decision({ row }: { row: Row }) {
  const refresh = useRefresh();
  const [day, setDay] = useState(row.last_working_day);
  const decide = useMutation({
    mutationFn: (approve: boolean) => api(`/resignations/${row.id}/decide`, { method: "POST", body: { approve, last_working_day: day } }),
    onSuccess: refresh,
  });
  return (
    <div className="mt-2 flex flex-wrap items-end gap-3">
      <Field label={`Last working day for ${row.person.name}`}>
        <input type="date" className={inputClass} value={day} onChange={(e) => setDay(e.target.value)} />
      </Field>
      <button type="button" className={buttonClass} disabled={!day || decide.isPending} onClick={() => decide.mutate(true)}>
        Accept
      </button>
      <button type="button" className={ghostButtonClass} disabled={decide.isPending} onClick={() => decide.mutate(false)}>
        Reject
      </button>
      <FormError message={decide.error?.message} />
    </div>
  );
}

/** HR decides resignations. */
export function Resignations() {
  const rows = useQuery({ queryKey: ["resignations"], queryFn: () => api<Row[]>("/resignations") });
  return (
    <div className="max-w-4xl space-y-5">
      <PageHeader title="Resignations" subtitle="Accepting one records the exit on the last working day." />
      <FormError message={rows.error?.message} />
      {rows.data?.length === 0 && <p className="text-sm text-ink-soft">No resignations.</p>}
      <ul className="space-y-3">
        {(rows.data ?? []).map((r) => (
          <li key={r.id} className="rounded-panel border border-line bg-surface p-4 text-sm">
            <span className="font-medium">
              {r.person.employee_code} {r.person.name}
            </span>{" "}
            <Pill tone={TONE[r.status]}>{r.status}</Pill>
            <span className="block text-ink-soft">
              Last working day {r.last_working_day}
              {r.reason ? `. ${r.reason}` : ""}
            </span>
            {r.status === "pending" && <Decision row={r} />}
          </li>
        ))}
      </ul>
    </div>
  );
}
