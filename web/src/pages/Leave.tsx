import { useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import {
  useCancelLeave,
  useDecideLeave,
  useLeavePreview,
  useLeaveRequests,
  useLeaveTypes,
  useMe,
  useRequestLeave,
} from "../api/hooks";
import type { LeaveRequestRow } from "../api/types";
import { buttonClass, Field, FormError, inputClass, Panel } from "../components/Form";
import { PersonPicker } from "../components/PersonPicker";
import { isoDate } from "../lib/shift";

const STATES = [
  { value: "pending", label: "Waiting for a decision" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
  { value: "cancelled", label: "Cancelled" },
  { value: "", label: "All" },
];
const STATE_LABEL: Record<string, string> = {
  pending: "Waiting",
  approved: "Approved",
  rejected: "Rejected",
  cancelled: "Cancelled",
};
const fieldsOf = (error: unknown): Record<string, string> => (error instanceof ApiError ? error.fields : {});

export function Leave() {
  const { data: me } = useMe();
  const can = (p: string) => me?.permissions.includes(p) ?? false;
  const [status, setStatus] = useState("pending");
  const list = useLeaveRequests(status);

  if (list.isError)
    return (
      <p role="alert" className="text-sm">
        You do not have permission to view leave.
      </p>
    );
  return (
    <div className="max-w-4xl space-y-4">
      <h1 className="text-xl font-bold tracking-tight">Leave</h1>
      {can("leave.request") && <NewRequest />}
      <label className="block text-sm font-medium">
        Show
        <select className={`${inputClass} max-w-64`} value={status} onChange={(e) => setStatus(e.target.value)}>
          {STATES.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
      </label>
      {list.data?.length === 0 && <p className="text-sm text-ink-soft">No leave requests here.</p>}
      <ul className="space-y-3">
        {list.data?.map((r) => (
          <RequestCard
            key={r.id}
            item={r}
            canApprove={can("leave.approve")}
            canCancel={can("leave.request")}
            mine={r.requested_by_id === me?.id}
          />
        ))}
      </ul>
    </div>
  );
}

function NewRequest() {
  const types = useLeaveTypes();
  const request = useRequestLeave();
  const today = isoDate(new Date());
  const [form, setForm] = useState({ person: "", leave_type: "", start_date: today, end_date: today, half_day: false, reason: "" });
  const preview = useLeavePreview(form.person, form.start_date, form.end_date, form.half_day);
  const errors = fieldsOf(request.error);
  const active = types.data?.filter((t) => t.is_active) ?? [];
  const single = form.start_date === form.end_date;

  function submit(e: FormEvent) {
    e.preventDefault();
    request.mutate(form, { onSuccess: () => setForm({ ...form, reason: "", half_day: false }) });
  }
  return (
    <Panel title="New leave request">
      <form onSubmit={submit} className="space-y-3" noValidate>
        <PersonPicker value={form.person} onChange={(person) => setForm({ ...form, person })} error={errors.person} />
        <div className="grid gap-3 sm:grid-cols-4">
          <Field label="Leave type" error={errors.leave_type}>
            <select className={inputClass} value={form.leave_type} onChange={(e) => setForm({ ...form, leave_type: e.target.value })}>
              <option value="">Choose a type</option>
              {active.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="From" error={errors.start_date}>
            <input
              type="date"
              className={inputClass}
              value={form.start_date}
              onChange={(e) => e.target.value && setForm({ ...form, start_date: e.target.value, end_date: e.target.value > form.end_date ? e.target.value : form.end_date })}
            />
          </Field>
          <Field label="To" error={errors.end_date}>
            <input
              type="date"
              className={inputClass}
              value={form.end_date}
              min={form.start_date}
              onChange={(e) => e.target.value && setForm({ ...form, end_date: e.target.value, half_day: e.target.value === form.start_date ? form.half_day : false })}
            />
          </Field>
          <label className="flex items-center gap-2 self-end pb-2 text-sm">
            <input
              type="checkbox"
              checked={form.half_day}
              disabled={!single}
              onChange={(e) => setForm({ ...form, half_day: e.target.checked })}
            />
            Half day
          </label>
        </div>
        <Field label="Reason" error={errors.reason}>
          <input className={inputClass} value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} />
        </Field>
        {preview.data && (
          <p role="status" className="text-sm text-ink-soft">
            This uses {preview.data.days} working {preview.data.days === "1.0" ? "day" : "days"}. Days off and holidays are not counted.
          </p>
        )}
        <div>
          <button type="submit" className={buttonClass} disabled={request.isPending}>
            Send request
          </button>
          <FormError message={request.error instanceof ApiError && !Object.keys(errors).length ? request.error.message : undefined} />
        </div>
      </form>
    </Panel>
  );
}

function RequestCard({ item, canApprove, canCancel, mine }: { item: LeaveRequestRow; canApprove: boolean; canCancel: boolean; mine: boolean }) {
  const decide = useDecideLeave();
  const cancel = useCancelLeave();
  const [note, setNote] = useState("");
  const range = item.start_date === item.end_date ? item.start_date : `${item.start_date} to ${item.end_date}`;
  const open = item.status === "pending" || item.status === "approved";
  return (
    <li className="rounded-panel border border-line bg-surface p-4 text-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <span className="font-semibold">{item.person.name}</span> <span className="text-ink-soft">{item.person.employee_code}</span>
        </div>
        <span className="font-medium">{STATE_LABEL[item.status]}</span>
      </div>
      <p className="mt-1 tabular-nums">
        {item.leave_type.name}, {range}, {item.days} {item.days === "1.0" ? "day" : "days"}
        {item.half_day ? " (half day)" : ""}
      </p>
      {item.reason && <p className="mt-1">{item.reason}</p>}
      {item.decision_note && <p className="mt-1 text-ink-soft">Note: {item.decision_note}</p>}
      {item.status === "pending" && canApprove && (
        <div className="mt-3">
          {mine ? (
            <p className="text-ink-soft">You raised this request, so someone else has to decide it.</p>
          ) : (
            <div className="flex flex-wrap items-end gap-2">
              <label className="min-w-56 flex-1 text-sm font-medium">
                Note (optional)
                <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} />
              </label>
              <button type="button" className={buttonClass} disabled={decide.isPending} onClick={() => decide.mutate({ id: item.id, decision: "approve", note })}>
                Approve
              </button>
              <button
                type="button"
                className="rounded-control border border-line-strong px-3 py-2 text-sm font-semibold"
                disabled={decide.isPending}
                onClick={() => decide.mutate({ id: item.id, decision: "reject", note })}
              >
                Reject
              </button>
            </div>
          )}
        </div>
      )}
      {open && canCancel && (
        <button type="button" className="mt-3 text-action underline" disabled={cancel.isPending} onClick={() => cancel.mutate(item.id)}>
          Cancel request for {item.person.employee_code}, {item.start_date}
        </button>
      )}
      <FormError message={decide.error instanceof Error ? decide.error.message : cancel.error instanceof Error ? cancel.error.message : undefined} />
    </li>
  );
}
