import { useChecklist, useStartChecklist, useToggleTask, type ChecklistKind } from "../api/hooks";
import { buttonClass, FormError } from "./Form";

const COPY = {
  onboarding: { title: "Onboarding checklist", text: "Tasks to finish when someone joins.", start: "Start onboarding checklist" },
  offboarding: { title: "Offboarding checklist", text: "Tasks to finish when someone leaves: equipment, dues, access, settlement.", start: "Start offboarding checklist" },
} as const;

/** One person's checklist: start it from the company's templates, then tick tasks off. */
export function ChecklistPanel({ id, kind, canManage }: { id: string; kind: ChecklistKind; canManage: boolean }) {
  const list = useChecklist(id, kind);
  const start = useStartChecklist(id, kind);
  const toggle = useToggleTask();
  const tasks = list.data?.tasks ?? [];
  const done = tasks.filter((t) => t.done_on).length;
  return (
    <section>
      <h2 className="text-base font-semibold">{COPY[kind].title}</h2>
      <p className="mt-1 text-sm text-ink-soft">{COPY[kind].text}</p>
      {tasks.length === 0 ? (
        <div className="mt-4">
          <p className="text-sm text-ink-soft">No checklist started yet.</p>
          {canManage && (
            <button type="button" className={`${buttonClass} mt-3`} disabled={start.isPending} onClick={() => start.mutate()}>
              {COPY[kind].start}
            </button>
          )}
        </div>
      ) : (
        <>
          <p className="mt-4 text-sm font-medium">
            {done} of {tasks.length} done
          </p>
          <ul className="mt-2 divide-y divide-line text-sm">
            {tasks.map((t) => (
              <li key={t.id} className="flex items-center gap-3 py-3">
                <input
                  type="checkbox"
                  id={`task-${t.id}`}
                  className="size-4 accent-ink"
                  checked={!!t.done_on}
                  disabled={!canManage || toggle.isPending}
                  onChange={() => toggle.mutate(t.id)}
                />
                <label htmlFor={`task-${t.id}`} className={t.done_on ? "text-ink-soft line-through" : ""}>
                  {t.title}
                </label>
                {t.done_on && <span className="ml-auto text-xs text-ink-soft">Done {t.done_on}</span>}
              </li>
            ))}
          </ul>
        </>
      )}
      <FormError message={list.error?.message ?? start.error?.message ?? toggle.error?.message} />
    </section>
  );
}
