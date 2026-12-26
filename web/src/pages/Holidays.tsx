import { CalendarDays, Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import { useAddHoliday, useHolidays, useMe, useRemoveHoliday } from "../api/hooks";
import { buttonClass, Field, FormError, ghostButtonClass, inputClass } from "../components/Form";
import { MonthCalendar, monthBounds, MonthSwitch, thisMonth } from "../components/MonthCalendar";
import { usePlantChoice } from "../components/PlantSelect";
import { EmptyState, PageHeader } from "../components/ui";
import { isoDate } from "../lib/shift";

const fieldsOf = (error: unknown): Record<string, string> => (error instanceof ApiError ? error.fields : {});
const longDate = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "long" });

export function Holidays() {
  const { data: me } = useMe();
  const canManage = me?.permissions.includes("leave.manage") ?? false;
  const [month, setMonth] = useState(thisMonth);
  const [selected, setSelected] = useState(isoDate(new Date()));
  const [adding, setAdding] = useState(false);
  const holidays = useHolidays(Number(month.slice(0, 4)));
  const remove = useRemoveHoliday();
  const { from, to } = monthBounds(month);
  const inMonth = (holidays.data ?? []).filter((h) => h.date >= from && h.date <= to);
  const byDate = (d: string) => (holidays.data ?? []).filter((h) => h.date === d);

  if (holidays.isError)
    return (
      <p role="alert" className="text-sm">
        You do not have permission to view holidays.
      </p>
    );
  return (
    <div>
      <PageHeader
        title="Holidays"
        subtitle="Company holiday calendar. Attendance and leave use it."
        actions={
          canManage && (
            <button type="button" className={buttonClass} onClick={() => setAdding((a) => !a)}>
              <Plus size={16} aria-hidden /> Add holiday
            </button>
          )
        }
        onRefresh={() => holidays.refetch()}
      />
      {adding && canManage && <AddHoliday initialDate={selected} onDone={() => setAdding(false)} />}
      <div className="mb-4 flex justify-end">
        <MonthSwitch month={month} onChange={setMonth} />
      </div>
      <div className="grid gap-5 lg:grid-cols-[1fr_20rem]">
        <MonthCalendar
          month={month}
          selected={selected}
          onSelect={setSelected}
          renderDay={(d) =>
            byDate(d).map((h) => (
              <span key={h.id} className="mt-1 block truncate rounded-md bg-shift-ms-bg px-1.5 py-0.5 text-[11px] font-medium text-shift-ms">
                {h.name}
              </span>
            ))
          }
        />
        <aside aria-label="Holidays this month" className="rounded-panel border border-line p-5">
          <h2 className="text-base font-semibold">{monthTitleOnly(month)} holidays</h2>
          {inMonth.length === 0 ? (
            <EmptyState icon={CalendarDays} title="No holidays this month" text={canManage ? "Add a holiday to show it on the calendar." : undefined} />
          ) : (
            <ul className="mt-3 divide-y divide-line">
              {inMonth.map((h) => (
                <li key={h.id} className="flex items-start justify-between gap-2 py-3 text-sm">
                  <div>
                    <p className="font-semibold">{h.name}</p>
                    <p className="text-ink-soft">
                      {longDate(h.date)} · {h.plant_name ?? "All plants"}
                    </p>
                  </div>
                  {canManage && (
                    <button type="button" aria-label={`Remove ${h.name}`} onClick={() => remove.mutate(h.id)} className="grid size-8 place-items-center rounded-full text-ink-soft hover:bg-wash hover:text-danger">
                      <Trash2 size={15} aria-hidden />
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </aside>
      </div>
    </div>
  );
}

const monthTitleOnly = (month: string) =>
  new Date(`${month}-01T00:00:00`).toLocaleDateString("en-IN", { month: "long" });

function AddHoliday({ initialDate, onDone }: { initialDate: string; onDone: () => void }) {
  const add = useAddHoliday();
  const { plants } = usePlantChoice();
  const [form, setForm] = useState({ date: initialDate, name: "", plant: "" });
  const errors = fieldsOf(add.error);
  function submit(e: FormEvent) {
    e.preventDefault();
    add.mutate({ ...form, plant: form.plant || null }, { onSuccess: onDone });
  }
  return (
    <form onSubmit={submit} className="mb-5 grid gap-3 rounded-panel border border-line bg-wash p-5 sm:grid-cols-4" aria-label="Add holiday" noValidate>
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
      <div className="flex items-end gap-2">
        <button type="submit" className={buttonClass} disabled={add.isPending}>
          Save holiday
        </button>
        <button type="button" className={ghostButtonClass} onClick={onDone}>
          Cancel
        </button>
      </div>
      <FormError message={add.error instanceof ApiError && !Object.keys(errors).length ? add.error.message : undefined} />
    </form>
  );
}
