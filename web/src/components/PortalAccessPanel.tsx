import { useState } from "react";
import { useLinkLogin, usePersonLogin, useUsers } from "../api/hooks";
import { buttonClass, Field, FormError } from "./Form";
import { Select } from "./ui";

/** Which login belongs to this employee. Once linked, the employee signs in and sees their own leave. */
export function PortalAccessPanel({ id }: { id: string }) {
  const current = usePersonLogin(id, true);
  const users = useUsers(true);
  const link = useLinkLogin(id);
  const [choice, setChoice] = useState("");
  const free = (users.data ?? []).filter((u) => !u.person_id && u.is_active);
  return (
    <section>
      <h2 className="text-base font-semibold">Portal access</h2>
      <p className="mt-1 text-sm text-ink-soft">
        Link a login to this employee so they can sign in and see their own leave. Create the login first under Users and roles.
      </p>
      <div className="mt-4 text-sm">
        {current.data?.user ? (
          <div className="flex flex-wrap items-center gap-3">
            <span>
              Signs in as <span className="font-medium">{current.data.username}</span>
            </span>
            <button type="button" className={buttonClass} disabled={link.isPending} onClick={() => link.mutate(null)}>
              Unlink login
            </button>
          </div>
        ) : (
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              link.mutate(choice, { onSuccess: () => setChoice("") });
            }}
          >
            <Field label="Login">
              <Select value={choice} onChange={(e) => setChoice(e.target.value)}>
                <option value="">Choose a login</option>
                {free.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.username}
                  </option>
                ))}
              </Select>
            </Field>
            <button type="submit" className={buttonClass} disabled={!choice || link.isPending}>
              Link login
            </button>
          </form>
        )}
      </div>
      <FormError message={link.error?.message ?? current.error?.message} />
    </section>
  );
}
