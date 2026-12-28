import { CalendarDays, Plus } from "lucide-react";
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
import { buttonClass, Field, FormError, ghostButtonClass, inputClass, Panel } from "../components/Form";
import { ExportCsv } from "../components/ExportCsv";
import { MonthCalendar, MonthSwitch, thisMonth } from "../components/MonthCalendar";
import { PersonPicker } from "../components/PersonPicker";
import { Avatar, EmptyState, PageHeader, Pill, Select, Tabs, tdClass, thClass } from "../components/ui";
import { isoDate } from "../lib/shift";

const STATES = [
  { value: "", label: "All requests" },
  { value: "pending", label: "Waiting for a decision" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
  { value: "cancelled", label: "Cancelled" },
];
const STATE_LABEL: Record<string, string> = {
  pending: "Waiting",
  approved: "Approved",
  rejected: "Rejected",
  cancelled: "Cancelled",
};
const fieldsOf = (error: unknown): Record<string, string> => (error instanceof ApiError ? error.fields : {});

const TONE: Record<string, "good" | "warn" | "danger" | "soft"> = { pending: "warn", approved: "good", rejected: "danger", cancelled: "soft" };
type Tab = "applied" | "approvals" | "calendar";

export function Leave() {
  const { data: me } = useMe();
  const can = (p: string) => me?.permissions.includes(p) ?? false;
  const [tab, setTab] = useState<Tab>("applied");
  const [status, setStatus] = useState("");
  const [adding, setAdding] = useState(false);
  const list = useLeaveRequests(status);
  const pending = useLeaveRequests("pending");

  if (list.isError)
    return (
      <p role="alert" className="text-sm">
        You do not have permission to view leave.
      </p>
    );
  const tabs: { key: Tab; label: string; count?: number }[] = [
    { key: "applied", label: "Applied" },
    ...(can("leave.approve") ? [{ key: "approvals" as Tab, label: "Approvals", count: pending.data?.length }] : []),
    { key: "calendar", label: "Calendar" },
  ];
  return (
    <div>
      <PageHeader
        title="Leave"
        count={list.data?.length}
        subtitle="Staff leave applications, approvals and the calendar. Leave types are under Leave settings."
        onRefresh={() => {
          list.refetch();
          pending.refetch();
        }}
        actions={
          can("leave.request") && (
            <button type="button" className={buttonClass} onClick={() => (setTab("applied"), setAdding((a) => !a))}>
              <Plus size={16} aria-hidden /> New leave request
            </button>
          )
        }
      />
      <Tabs tabs={tabs} active={tab} onChange={setTab} />

      {tab === "applied" && (
        <>
          {adding && can("leave.request") && <NewRequest onDone={() => setAdding(false)} />}
          <div className="mb-4">
            <Select aria-label="Show" value={status} onChange={(e) => setStatus(e.target.value)}>
              {STATES.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </Select>
          </div>
          <ExportCsv
            name="leave-requests"
            header={["Employee code", "Name", "Type", "From", "To", "Days", "Status", "Reason"]}
            rows={(list.data ?? []).map((r) => [r.person.employee_code, r.person.name, r.leave_type.name, r.start_date, r.end_date, r.days, r.status, r.reason])}
          />
          <div className="overflow-x-auto rounded-panel border border-line bg-surface">
            <table className="w-full min-w-[52rem] text-left text-sm">
              <thead className="bg-wash">
                <tr>
                  <th className={thClass}>Staff</th>
                  <th className={thClass}>Type</th>
                  <th className={thClass}>Dates</th>
                  <th className={thClass}>Days</th>
                  <th className={thClass}>Status</th>
                  <th className={thClass}>Reason</th>
                  <th className={thClass}>
                    <span className="sr-only">Action</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {list.data?.map((r) => (
                  <AppliedRow key={r.id} item={r} canCancel={can("leave.request")} />
                ))}
              </tbody>
            </table>
            {list.data?.length === 0 && <p className="px-4 py-8 text-sm text-ink-soft">No leave requests here.</p>}
          </div>
        </>
      )}

      {tab === "approvals" && (
        <>
          {pending.data?.length === 0 && <p className="text-sm text-ink-soft">No leave requests here.</p>}
          <ul className="max-w-4xl space-y-3">
            {pending.data?.map((r) => (
              <RequestCard key={r.id} item={r} canApprove={can("leave.approve")} canCancel={false} mine={r.requested_by_id === me?.id} />
            ))}
          </ul>
        </>
      )}

      {tab === "calendar" && <LeaveCalendar />}
    </div>
  );
}

const range = (r: LeaveRequestRow) => (r.start_date === r.end_date ? r.start_date : `${r.start_date} → ${r.end_date}`);

function AppliedRow({ item, canCancel }: { item: LeaveRequestRow; canCancel: boolean }) {
  const cancel = useCancelLeave();
  const open = item.status === "pending" || item.status === "approved";
  return (
    <tr className="border-t border-line align-top hover:bg-wash/70">
      <td className={tdClass}>
        <div className="flex items-center gap-3">
          <Avatar name={item.person.name} />
          <div>
            <div className="font-semibold">{item.person.name}</div>
            <div className="text-xs text-ink-soft">{item.person.employee_code}</div>
          </div>
        </div>
      </td>
      <td className={tdClass}>{item.leave_type.name}</td>
      <td className={`${tdClass} whitespace-nowrap tabular-nums`}>
        {range(item)}
        {item.half_day ? " (half day)" : ""}
      </td>
      <td className={`${tdClass} tabular-nums`}>{item.days}</td>
      <td className={tdClass}>
        <Pill tone={TONE[item.status]}>{STATE_LABEL[item.status]}</Pill>
      </td>
      <td className={tdClass}>
        {item.reason}
        {item.decision_note && <div className="text-xs text-ink-soft">Note: {item.decision_note}</div>}
      </td>
      <td className={`${tdClass} text-right`}>
        {open && canCancel && (
          <button
            type="button"
            className={`${ghostButtonClass} !px-3 !py-1.5 text-xs`}
            aria-label={`Cancel request for ${item.person.employee_code}, ${item.start_date}`}
            disabled={cancel.isPending}
            onClick={() => cancel.mutate(item.id)}
          >
            Cancel
          </button>
        )}
        <FormError message={cancel.error instanceof Error ? cancel.error.message : undefined} />
      </td>
    </tr>
  );
}

/** Who is out, day by day. Approved leave and requests still waiting are both shown, and told apart by their label. */
function LeaveCalendar() {
  const [month, setMonth] = useState(thisMonth);
  const [selected, setSelected] = useState(isoDate(new Date()));
  const all = useLeaveRequests("");
  const live = (all.data ?? []).filter((r) => r.status === "pending" || r.status === "approved");
  const on = (d: string) => live.filter((r) => r.start_date <= d && r.end_date >= d);
  const out = on(selected);
  return (
    <div>
      <div className="mb-4 flex justify-end">
        <MonthSwitch month={month} onChange={setMonth} />
      </div>
      <div className="grid gap-5 lg:grid-cols-[1fr_20rem]">
        <MonthCalendar
          month={month}
          selected={selected}
          onSelect={setSelected}
          renderDay={(d) => {
            const here = on(d);
            return (
              <span className="mt-1 block space-y-1">
                {here.slice(0, 2).map((r) => (
                  <span key={r.id} className={`block truncate rounded-md px-1.5 py-0.5 text-[11px] font-medium ${r.status === "approved" ? "bg-emerald-100 text-emerald-900" : "bg-amber-100 text-amber-900"}`}>
                    {r.person.name}
                    {r.status === "pending" ? " (waiting)" : ""}
                  </span>
                ))}
                {here.length > 2 && <span className="block text-[11px] text-ink-soft">+{here.length - 2} more</span>}
              </span>
            );
          }}
        />
        <aside aria-label="Who is out" className="rounded-panel border border-line p-5">
          <h2 className="text-base font-semibold">Who's out · {selected}</h2>
          {out.length === 0 ? (
            <EmptyState icon={CalendarDays} title="Nobody out" text="No approved or pending leave on this day." />
          ) : (
            <ul className="mt-3 divide-y divide-line">
              {out.map((r) => (
                <li key={r.id} className="flex items-center gap-3 py-3 text-sm">
                  <Avatar name={r.person.name} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold">{r.person.name}</p>
                    <p className="truncate text-ink-soft">
                      {r.leave_type.name} · {range(r)}
                    </p>
                  </div>
                  <Pill tone={TONE[r.status]}>{STATE_LABEL[r.status]}</Pill>
                </li>
              ))}
            </ul>
          )}
        </aside>
      </div>
    </div>
  );
}

function NewRequest({ onDone }: { onDone: () => void }) {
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
    request.mutate(form, { onSuccess: () => (setForm({ ...form, reason: "", half_day: false }), onDone()) });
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
    <li className="rounded-panel border border-line bg-surface p-5 text-sm">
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
      <a className="mt-2 inline-block text-action underline" href={`/api/v1/leave-requests/${item.id}/pdf`}>
        Print slip for {item.person.employee_code}, {item.start_date}
      </a>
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
                className={ghostButtonClass}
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
