import { useState, type FormEvent } from "react";
import { useExitPerson, usePerson, useSettlement } from "../api/hooks";
import { rupees } from "../lib/money";
import { buttonClass, Field, FormError, inputClass, Panel } from "./Form";

export function ExitPanel({ id, canManage, canSeePay }: { id: string; canManage: boolean; canSeePay: boolean }) {
  const person = usePerson(id);
  const exit = useExitPerson(id);
  const status = person.data?.status;
  const leaving = status === "exited" || status === "notice";
  const settlement = useSettlement(id, canSeePay && leaving);
  const [day, setDay] = useState("");
  const [confirming, setConfirming] = useState(false);
  function submit(e: FormEvent) {
    e.preventDefault();
    if (!confirming) return setConfirming(true);
    exit.mutate({ last_working_day: day }, { onSettled: () => setConfirming(false) });
  }
  const s = settlement.data;
  if (!canManage && !s) return null;
  return (
    <Panel title="Leaving">
      {status === "exited" && <p className="text-sm">This person has left.</p>}
      {status === "notice" && <p className="text-sm">This person is serving notice.</p>}
      {canManage && status !== "exited" && (
        <form onSubmit={submit} className="mt-2 flex flex-wrap items-end gap-3" noValidate>
          <Field label="Last working day">
            <input type="date" className={inputClass} value={day} onChange={(e) => setDay(e.target.value)} />
          </Field>
          <button type="submit" className={buttonClass} disabled={!day || exit.isPending}>
            {confirming ? "Confirm exit" : "Record exit"}
          </button>
        </form>
      )}
      <FormError message={exit.error?.message} />
      {s && (
        <dl className="mt-4 grid gap-2 text-sm sm:grid-cols-2">
          <dt className="text-ink-soft">Gratuity</dt>
          <dd>{!s.gratuity ? "No gratuity rule entered" : s.gratuity.eligible ? rupees(s.gratuity.amount) : "Not eligible"}</dd>
          <dt className="text-ink-soft">Loans still owed</dt>
          <dd>{rupees(s.loans_outstanding)}</dd>
          <dt className="text-ink-soft">Leave not taken</dt>
          <dd>{s.leave_left.map((x) => `${x.name}: ${x.days}`).join(", ") || "None"}</dd>
          <dt className="text-ink-soft">Equipment not returned</dt>
          <dd>{s.assets_not_returned?.length ? s.assets_not_returned.map((x) => `${x.tag} ${x.kind}`).join(", ") : "None"}</dd>
        </dl>
      )}
    </Panel>
  );
}
