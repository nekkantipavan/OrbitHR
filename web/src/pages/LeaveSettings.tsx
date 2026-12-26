import { useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import { useAddHoliday, useHolidays, useLeaveTypes, useMe, useRemoveHoliday, useSaveLeaveType } from "../api/hooks";
import type { LeaveType } from "../api/types";
import { buttonClass, Field, FormError, inputClass, Panel } from "../components/Form";
import { usePlantChoice } from "../components/PlantSelect";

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
    <div className="max-w-3xl space-y-4">
      <h1 className="text-xl font-bold tracking-tight">Leave settings</h1>
      <TypesPanel types={types.data ?? []} canManage={canManage} />
      <HolidaysPanel canManage={canManage} />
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

function HolidaysPanel({ canManage }: { canManage: boolean }) {
  const [year, setYear] = useState(new Date().getFullYear());
  const holidays = useHolidays(year);
  const add = useAddHoliday();
  const remove = useRemoveHoliday();
  const { plants } = usePlantChoice();
  const [form, setForm] = useState({ date: "", name: "", plant: "" });
  const errors = fieldsOf(add.error);
  function submit(e: FormEvent) {
    e.preventDefault();
    add.mutate({ ...form, plant: form.plant || null }, { onSuccess: () => setForm({ date: "", name: "", plant: "" }) });
  }
  return (
    <Panel title="Holidays">
      <div className="mb-3 flex items-center gap-2 text-sm">
        <button type="button" className="rounded-control border border-line-strong px-3 py-2" onClick={() => setYear(year - 1)}>
          Previous year
        </button>
        <span className="font-medium tabular-nums" aria-live="polite">
          {year}
        </span>
        <button type="button" className="rounded-control border border-line-strong px-3 py-2" onClick={() => setYear(year + 1)}>
          Next year
        </button>
      </div>
      {holidays.data?.length === 0 && <p className="text-sm text-ink-soft">No holidays entered for {year}.</p>}
      <ul className="divide-y divide-line text-sm">
        {holidays.data?.map((h) => (
          <li key={h.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2">
            <span className="font-medium tabular-nums">{h.date}</span>
            <span>{h.name}</span>
            <span className="text-ink-soft">{h.plant_name ?? "All plants"}</span>
            {canManage && (
              <button type="button" className="ml-auto text-action underline" disabled={remove.isPending} onClick={() => remove.mutate(h.id)}>
                Remove {h.name}
              </button>
            )}
          </li>
        ))}
      </ul>
      {canManage && (
        <form onSubmit={submit} className="mt-4 grid gap-3 sm:grid-cols-4" noValidate>
          <Field label="Holiday date" error={errors.date}>
            <input type="date" className={inputClass} value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
          </Field>
          <Field label="Holiday name" error={errors.name}>
            <input className={inputClass} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </Field>
          <Field label="Applies to" error={errors.plant}>
            <select className={inputClass} value={form.plant} onChange={(e) => setForm({ ...form, plant: e.target.value })}>
              <option value="">All plants</option>
              {plants.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </Field>
          <div className="self-end">
            <button type="submit" className={buttonClass} disabled={add.isPending}>
              Add holiday
            </button>
          </div>
        </form>
      )}
      <FormError message={add.error instanceof ApiError && !Object.keys(errors).length ? add.error.message : undefined} />
    </Panel>
  );
}
