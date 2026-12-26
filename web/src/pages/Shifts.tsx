import { useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import { useMe, usePatterns, useSavePattern, useSaveShift, useShifts } from "../api/hooks";
import type { RotationPattern, Shift } from "../api/types";
import { buttonClass, Field, FormError, inputClass, Panel } from "../components/Form";
import { ShiftChip } from "../components/ShiftChip";

const fieldsOf = (error: unknown): Record<string, string> => (error instanceof ApiError ? error.fields : {});
const hhmm = (t: string | null) => (t ? t.slice(0, 5) : "");

export function Shifts() {
  const { data: me } = useMe();
  const canManage = me?.permissions.includes("shifts.manage") ?? false;
  const shifts = useShifts();
  const patterns = usePatterns();

  if (shifts.isError)
    return (
      <p role="alert" className="text-sm">
        You do not have permission to view shifts.
      </p>
    );

  return (
    <div className="max-w-3xl space-y-4">
      <h1 className="text-xl font-bold tracking-tight">Shifts</h1>
      <p className="text-sm text-ink-soft">
        Each company defines its own shifts and rotations here. Times can be added later; a shift that ends at or before
        its start runs past midnight.
      </p>
      <ShiftsPanel shifts={shifts.data ?? []} canManage={canManage} />
      <PatternsPanel patterns={patterns.data ?? []} shifts={shifts.data ?? []} canManage={canManage} />
    </div>
  );
}

function ShiftForm({ shift, onDone }: { shift?: Shift; onDone: () => void }) {
  const save = useSaveShift(shift?.id);
  const [form, setForm] = useState({
    code: shift?.code ?? "",
    name: shift?.name ?? "",
    start_time: hhmm(shift?.start_time ?? null),
    end_time: hhmm(shift?.end_time ?? null),
    colour: shift?.colour ?? "#5b6b78",
    is_active: shift?.is_active ?? true,
  });
  const errors = fieldsOf(save.error);
  const text = (key: "code" | "name" | "start_time" | "end_time" | "colour") => ({
    value: form[key],
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: e.target.value }),
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate(
      { ...form, start_time: form.start_time || null, end_time: form.end_time || null },
      { onSuccess: onDone },
    );
  }
  return (
    <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-3" noValidate>
      <Field label="Code" error={errors.code}>
        <input className={inputClass} {...text("code")} />
      </Field>
      <Field label="Name" error={errors.name}>
        <input className={inputClass} {...text("name")} />
      </Field>
      <Field label="Colour" error={errors.colour}>
        <input type="color" className={`${inputClass} h-10 p-1`} {...text("colour")} />
      </Field>
      <Field label="Starts at" error={errors.start_time}>
        <input type="time" className={inputClass} {...text("start_time")} />
      </Field>
      <Field label="Ends at" error={errors.end_time}>
        <input type="time" className={inputClass} {...text("end_time")} />
      </Field>
      {shift && (
        <label className="flex items-center gap-2 self-end pb-2 text-sm">
          <input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
          In use
        </label>
      )}
      <div className="sm:col-span-3">
        <button type="submit" disabled={save.isPending} className={buttonClass}>
          {shift ? "Save shift" : "Add shift"}
        </button>
        {shift && (
          <button type="button" onClick={onDone} className="ml-3 text-sm text-action underline">
            Cancel
          </button>
        )}
        {save.isError && !Object.keys(errors).length && <FormError message={save.error.message} />}
      </div>
    </form>
  );
}

function ShiftsPanel({ shifts, canManage }: { shifts: Shift[]; canManage: boolean }) {
  const [editing, setEditing] = useState<string | null>(null);
  return (
    <Panel title="Shift list">
      {shifts.length === 0 && <p className="text-sm text-ink-soft">No shifts yet.</p>}
      <ul className="divide-y divide-line text-sm">
        {shifts.map((s) => (
          <li key={s.id} className="py-2">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <ShiftChip shift={s} />
              <span className="font-medium">{s.name}</span>
              <span className="tabular-nums text-ink-soft">
                {s.start_time ? `${hhmm(s.start_time)} to ${hhmm(s.end_time)}${s.ends_next_day ? " (next day)" : ""}` : "Times not set"}
              </span>
              {!s.is_active && <span className="rounded-control bg-paper px-2 py-0.5 text-xs">Not in use</span>}
              {canManage && editing !== s.id && (
                <button
                  type="button"
                  className="ml-auto text-sm text-action underline"
                  onClick={() => setEditing(s.id)}
                  aria-label={`Edit ${s.code}`}
                >
                  Edit
                </button>
              )}
            </div>
            {editing === s.id && <ShiftForm shift={s} onDone={() => setEditing(null)} />}
          </li>
        ))}
      </ul>
      {canManage && (
        <div className="mt-4 border-t border-line pt-3">
          <h3 className="text-sm font-semibold">Add a shift</h3>
          <ShiftForm onDone={() => undefined} />
        </div>
      )}
    </Panel>
  );
}

function PatternForm({ pattern, shifts, onDone }: { pattern?: RotationPattern; shifts: Shift[]; onDone: () => void }) {
  const save = useSavePattern(pattern?.id);
  const [name, setName] = useState(pattern?.name ?? "");
  const [steps, setSteps] = useState<string[]>(pattern?.step_shifts.map((s) => s.id) ?? [""]);
  const errors = fieldsOf(save.error);
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(
          { name, steps: steps.filter(Boolean) },
          {
            onSuccess: () => {
              if (!pattern) {
                setName("");
                setSteps([""]);
              }
              onDone();
            },
          },
        );
      }}
      className="mt-3 space-y-3"
      noValidate
    >
      <Field label="Pattern name" error={errors.name}>
        <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <div className="grid gap-3 sm:grid-cols-3">
        {steps.map((value, i) => (
          <Field key={i} label={`Week ${i + 1}`}>
            <select
              className={inputClass}
              value={value}
              onChange={(e) => setSteps(steps.map((v, j) => (j === i ? e.target.value : v)))}
            >
              <option value="">Choose</option>
              {shifts
                .filter((s) => s.is_active || s.id === value)
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code}, {s.name}
                  </option>
                ))}
            </select>
          </Field>
        ))}
      </div>
      {errors.steps && <FormError message={`Weeks: ${errors.steps}`} />}
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="text-sm text-action underline" onClick={() => setSteps([...steps, ""])} disabled={steps.length >= 12}>
          Add a week
        </button>
        {steps.length > 1 && (
          <button type="button" className="text-sm text-action underline" onClick={() => setSteps(steps.slice(0, -1))}>
            Remove last week
          </button>
        )}
        <button type="submit" disabled={save.isPending} className={buttonClass}>
          {pattern ? "Save pattern" : "Add pattern"}
        </button>
        {pattern && (
          <button type="button" onClick={onDone} className="text-sm text-action underline">
            Cancel
          </button>
        )}
      </div>
      {save.isError && !Object.keys(errors).length && <FormError message={save.error.message} />}
    </form>
  );
}

function PatternsPanel({ patterns, shifts, canManage }: { patterns: RotationPattern[]; shifts: Shift[]; canManage: boolean }) {
  const [editing, setEditing] = useState<string | null>(null);
  return (
    <Panel title="Rotation patterns">
      <p className="mb-2 text-sm text-ink-soft">One shift per week, repeating. A person on a pattern moves to the next week's shift every Monday.</p>
      {patterns.length === 0 && <p className="text-sm text-ink-soft">No rotation patterns yet.</p>}
      <ul className="divide-y divide-line text-sm">
        {patterns.map((p) => (
          <li key={p.id} className="py-2">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className="font-medium">{p.name}</span>
              <span className="flex flex-wrap items-center gap-1">
                {p.step_shifts.map((s, i) => (
                  <ShiftChip key={i} shift={s} />
                ))}
              </span>
              {canManage && editing !== p.id && (
                <button type="button" className="ml-auto text-sm text-action underline" onClick={() => setEditing(p.id)} aria-label={`Edit ${p.name}`}>
                  Edit
                </button>
              )}
            </div>
            {editing === p.id && <PatternForm pattern={p} shifts={shifts} onDone={() => setEditing(null)} />}
          </li>
        ))}
      </ul>
      {canManage && (
        <div className="mt-4 border-t border-line pt-3">
          <h3 className="text-sm font-semibold">Add a pattern</h3>
          <PatternForm shifts={shifts} onDone={() => undefined} />
        </div>
      )}
    </Panel>
  );
}
