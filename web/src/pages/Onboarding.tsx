import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useAddTemplate, useChecklistDesk, useMe, useRemoveTemplate, useTemplates, type ChecklistKind } from "../api/hooks";
import { buttonClass, Field, FormError, inputClass } from "../components/Form";
import { PageHeader, Tabs } from "../components/ui";

/** Who is mid-onboarding or mid-exit, and the tasks every checklist starts with. */
export function Onboarding() {
  const { data: me } = useMe();
  const can = (p: string) => me?.permissions.includes(p) ?? false;
  const [kind, setKind] = useState<ChecklistKind>("onboarding");
  const desk = useChecklistDesk(kind, can("checklists.view"));
  const templates = useTemplates(kind, can("checklists.view"));
  const add = useAddTemplate();
  const remove = useRemoveTemplate();
  const [title, setTitle] = useState("");
  function submit(e: FormEvent) {
    e.preventDefault();
    add.mutate({ kind, title }, { onSuccess: () => setTitle("") });
  }
  return (
    <div className="max-w-5xl">
      <PageHeader title="Onboarding and exit" subtitle="Checklists for people joining and leaving. Open a person to start theirs." />
      <Tabs
        tabs={[
          { key: "onboarding" as ChecklistKind, label: "Onboarding" },
          { key: "offboarding" as ChecklistKind, label: "Exit checklists" },
        ]}
        active={kind}
        onChange={setKind}
      />
      <div className="divide-y divide-line [&>section]:py-7 [&>section:first-child]:pt-0">
        <section>
          <h2 className="text-base font-semibold">In progress</h2>
          {desk.data?.length === 0 && <p className="mt-3 text-sm text-ink-soft">No one has a checklist yet.</p>}
          <ul className="mt-2 divide-y divide-line text-sm">
            {(desk.data ?? []).map((r) => (
              <li key={r.person.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <Link className="font-medium underline-offset-4 hover:underline" to={`/employees/${r.person.id}?tab=${kind === "onboarding" ? "onboarding" : "profile"}`}>
                  {r.person.employee_code} {r.person.name}
                </Link>
                <span className="flex items-center gap-3">
                  <span className="h-2 w-32 overflow-hidden rounded-full bg-wash">
                    <span className="block h-full bg-ink" style={{ width: `${(r.done / r.total) * 100}%` }} />
                  </span>
                  <span className="text-ink-soft">{r.done} of {r.total}</span>
                </span>
              </li>
            ))}
          </ul>
        </section>
        <section>
          <h2 className="text-base font-semibold">Task templates</h2>
          <p className="mt-1 text-sm text-ink-soft">New checklists copy these tasks. Changing them does not touch checklists already started.</p>
          <ul className="mt-2 divide-y divide-line text-sm">
            {(templates.data ?? []).map((t) => (
              <li key={t.id} className="flex items-center justify-between gap-3 py-2.5">
                <span>{t.title}</span>
                {can("checklists.manage") && (
                  <button type="button" className="text-ink-soft underline-offset-4 hover:underline" onClick={() => remove.mutate(t.id)}>
                    Remove {t.title}
                  </button>
                )}
              </li>
            ))}
          </ul>
          {can("checklists.manage") && (
            <form onSubmit={submit} className="mt-3 flex flex-wrap items-end gap-3" noValidate>
              <Field label="New task">
                <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Add to WhatsApp group" />
              </Field>
              <button type="submit" className={buttonClass} disabled={!title || add.isPending}>Add task</button>
            </form>
          )}
          <FormError message={add.error?.message ?? remove.error?.message} />
        </section>
      </div>
    </div>
  );
}
