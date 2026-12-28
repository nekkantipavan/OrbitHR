import { useState, type FormEvent } from "react";
import { useChangePassword, useMe } from "../api/hooks";
import { buttonClass, Field, FormError, inputClass, Panel } from "../components/Form";
import { MfaPanel } from "../components/MfaPanel";
import { PageHeader } from "../components/ui";

export function Account() {
  const { data: me } = useMe();
  const change = useChangePassword();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [mismatch, setMismatch] = useState(false);
  function submit(e: FormEvent) {
    e.preventDefault();
    setMismatch(next !== again);
    if (next !== again) return;
    change.mutate(
      { current_password: current, new_password: next },
      {
        onSuccess: () => {
          setCurrent("");
          setNext("");
          setAgain("");
        },
      },
    );
  }
  return (
    <div className="max-w-2xl space-y-5">
      <PageHeader title="Account and security" subtitle={me ? `${me.username} at ${me.tenant.name}` : ""} />
      <Panel title="Change password">
        <form onSubmit={submit} className="grid gap-3" noValidate>
          <Field label="Current password">
            <input type="password" autoComplete="current-password" className={inputClass} value={current} onChange={(e) => setCurrent(e.target.value)} />
          </Field>
          <Field label="New password">
            <input type="password" autoComplete="new-password" className={inputClass} value={next} onChange={(e) => setNext(e.target.value)} />
          </Field>
          <Field label="New password again">
            <input type="password" autoComplete="new-password" className={inputClass} value={again} onChange={(e) => setAgain(e.target.value)} />
          </Field>
          <div>
            <button type="submit" className={buttonClass} disabled={change.isPending}>
              Change password
            </button>
          </div>
          <FormError message={mismatch ? "The two new passwords are not the same." : change.error?.message} />
          {change.isSuccess && (
            <p role="status" className="text-sm">
              Password changed.
            </p>
          )}
        </form>
      </Panel>
      <MfaPanel />
    </div>
  );
}
