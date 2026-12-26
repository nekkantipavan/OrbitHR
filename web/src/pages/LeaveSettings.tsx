import { useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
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
    </div>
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
    </li>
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
