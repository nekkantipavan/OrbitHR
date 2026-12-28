import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, ApiError } from "../api/client";
import { useLeaveTypes, useMe, useSaveLeaveType } from "../api/hooks";
import type { LeaveType } from "../api/types";
import { buttonClass, Field, inputClass, Panel } from "../components/Form";
import { PageHeader } from "../components/ui";

const fieldsOf = (error: unknown): Record<string, string> => (error instanceof ApiError ? error.fields : {});

export function LeaveSettings() {
  const { data: me } = useMe();
  const canManage = me?.permissions.includes("leave.manage") ?? false;
  const types = useLeaveTypes();
  if (types.isError)
    return (
      <p role="alert" className="text-sm">
        You do not have permission to view leave settings.
      </p>
    );
  return (
    <div className="max-w-4xl space-y-5">
      <PageHeader title="Leave settings" subtitle="Leave types and their yearly limits. Holidays are on the Holidays page." />
      <TypesPanel types={types.data ?? []} canManage={canManage} />
      {canManage && <YearEnd />}
    </div>
  );
}

function YearEnd() {
  const thisYear = new Date().getFullYear();
  const [year, setYear] = useState(new Date().getMonth() === 11 ? thisYear : thisYear - 1);
  const run = useMutation({ mutationFn: () => api<{ year: number; credited: number }>("/leave-rollover", { method: "POST", body: { year } }) });
  return (
    <Panel title="Year end">
      <p className="mb-3 text-sm text-ink-soft">
        Moves unused days into the next year, up to each type's limit. Running it again replaces what it moved before.
      </p>
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Year that is ending">
          <input type="number" className={inputClass} value={year} onChange={(e) => setYear(Number(e.target.value))} />
        </Field>
        <button type="button" className={buttonClass} disabled={run.isPending} onClick={() => run.mutate()}>
          Carry leave forward
        </button>
      </div>
      {run.data && <p className="mt-2 text-sm">Carried {run.data.credited} balances into {run.data.year + 1}.</p>}
      {run.isError && <p role="alert" className="mt-2 text-sm">{run.error.message}</p>}
    </Panel>
  );
}

function TypesPanel({ types, canManage }: { types: LeaveType[]; canManage: boolean }) {
  return (
    <Panel title="Leave types">
      <p className="mb-3 text-sm text-ink-soft">
        Each company decides what leave it gives. The yearly limit is counted per calendar year in working days; leave it
        empty for no limit (for example unpaid leave).
      </p>
      {types.length === 0 && <p className="text-sm text-ink-soft">No leave types yet.</p>}
      <ul className="divide-y divide-line text-sm">
        {types.map((t) => (
          <TypeRow key={t.id} type={t} canManage={canManage} />
        ))}
      </ul>
      {canManage && <AddType />}
    </Panel>
  );
}

function TypeRow({ type, canManage }: { type: LeaveType; canManage: boolean }) {
  const save = useSaveLeaveType(type.id);
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2">
      <span className="font-medium">{type.name}</span>
      <span className="text-ink-soft">
        {type.code}, {type.is_paid ? "paid" : "unpaid"}, {type.annual_days ? `${type.annual_days} days a year` : "no yearly limit"}
      </span>
      {!type.is_active && <span className="text-ink-soft">Not in use</span>}
      {canManage && (
        <button type="button" className="ml-auto text-action underline" disabled={save.isPending} onClick={() => save.mutate({ is_active: !type.is_active })}>
          {type.is_active ? `Stop using ${type.code}` : `Use ${type.code} again`}
        </button>
      )}
      {canManage && <TypeRules type={type} />}
    </li>
  );
}

function TypeRules({ type }: { type: LeaveType }) {
  const save = useSaveLeaveType(type.id);
  const [form, setForm] = useState({
    notice_days: String(type.notice_days ?? 0),
    max_days_per_request: type.max_days_per_request ?? "",
    carry_forward_max: type.carry_forward_max ?? "0",
    accrual: type.accrual ?? "yearly",
    reason_required: type.reason_required ?? false,
    allowed_in_probation: type.allowed_in_probation ?? true,
  });
  const errors = fieldsOf(save.error);
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate({
      ...form,
      notice_days: Number(form.notice_days || 0),
      carry_forward_max: form.carry_forward_max || "0",
      max_days_per_request: form.max_days_per_request === "" ? null : form.max_days_per_request,
    });
  }
  return (
    <details className="basis-full">
      <summary className="cursor-pointer text-ink-soft">Rules for {type.code}</summary>
      <form onSubmit={submit} className="mt-2 grid gap-3 sm:grid-cols-2" noValidate>
        <Field label="Days of notice" error={errors.notice_days}>
          <input type="number" min={0} className={inputClass} value={form.notice_days} onChange={(e) => setForm({ ...form, notice_days: e.target.value })} />
        </Field>
        <Field label="Most days at a time" error={errors.max_days_per_request}>
          <input type="number" min={0.5} step="0.5" className={inputClass} value={form.max_days_per_request} onChange={(e) => setForm({ ...form, max_days_per_request: e.target.value })} />
        </Field>
        <Field label="Days carried to next year" error={errors.carry_forward_max}>
          <input type="number" min={0} step="0.5" className={inputClass} value={form.carry_forward_max} onChange={(e) => setForm({ ...form, carry_forward_max: e.target.value })} />
        </Field>
        <Field label="When days are earned" error={errors.accrual}>
          <select className={inputClass} value={form.accrual} onChange={(e) => setForm({ ...form, accrual: e.target.value as "yearly" | "monthly" })}>
            <option value="yearly">All at the start of the year</option>
            <option value="monthly">One twelfth each month</option>
          </select>
        </Field>
        <label className="flex items-center gap-2 sm:col-start-1">
          <input type="checkbox" checked={form.reason_required} onChange={(e) => setForm({ ...form, reason_required: e.target.checked })} />
          A reason is needed
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={form.allowed_in_probation} onChange={(e) => setForm({ ...form, allowed_in_probation: e.target.checked })} />
          Allowed during probation
        </label>
        <div className="sm:col-span-2">
          <button type="submit" className={buttonClass} disabled={save.isPending}>
            Save rules for {type.code}
          </button>
          {save.isSuccess && <span className="ml-3 text-ink-soft">Saved</span>}
        </div>
      </form>
    </details>
  );
}

function AddType() {
  const save = useSaveLeaveType();
  const [form, setForm] = useState({ code: "", name: "", annual_days: "", is_paid: true });
  const errors = fieldsOf(save.error);
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate(
      { ...form, annual_days: form.annual_days === "" ? null : form.annual_days },
      { onSuccess: () => setForm({ code: "", name: "", annual_days: "", is_paid: true }) },
    );
  }
  return (
    <form onSubmit={submit} className="mt-4 grid gap-3 sm:grid-cols-4" noValidate>
      <Field label="Type code" error={errors.code}>
        <input className={inputClass} value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} />
      </Field>
      <Field label="Type name" error={errors.name}>
        <input className={inputClass} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
      </Field>
      <Field label="Days a year" error={errors.annual_days}>
        <input type="number" min={0} step="0.5" className={inputClass} value={form.annual_days} onChange={(e) => setForm({ ...form, annual_days: e.target.value })} />
      </Field>
      <label className="flex items-center gap-2 self-end pb-2 text-sm">
        <input type="checkbox" checked={form.is_paid} onChange={(e) => setForm({ ...form, is_paid: e.target.checked })} />
        Paid leave
      </label>
      <div className="sm:col-span-4">
        <button type="submit" className={buttonClass} disabled={save.isPending}>
          Add leave type
        </button>
      </div>
    </form>
  );
}
