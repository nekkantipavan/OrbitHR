import { useState, type FormEvent } from "react";
import { useAssets, useIssueAsset, usePersonAssets, useReturnAsset } from "../api/hooks";
import { buttonClass, Field, FormError, inputClass, Panel } from "./Form";
import { Pill, Select } from "./ui";

/** Equipment an employee holds, with issue and return. Shown on the employee page and offered right after joining. */
export function AssetsPanel({ id, canManage }: { id: string; canManage: boolean }) {
  const history = usePersonAssets(id);
  const stock = useAssets(canManage);
  const issue = useIssueAsset(id);
  const back = useReturnAsset();
  const [asset, setAsset] = useState("");
  const [note, setNote] = useState("");
  const available = (stock.data ?? []).filter((a) => a.status === "in_stock");
  function submit(e: FormEvent) {
    e.preventDefault();
    issue.mutate({ asset, note }, { onSuccess: () => { setAsset(""); setNote(""); } });
  }
  const rows = history.data ?? [];
  return (
    <Panel title="Equipment">
      {rows.length === 0 && <p className="text-sm text-ink-soft">Nothing issued yet.</p>}
      <ul className="divide-y divide-line text-sm">
        {rows.map((r) => (
          <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
            <span>
              <span className="font-medium">{r.asset.tag}</span> {r.asset.kind}
              {r.asset.make_model && `, ${r.asset.make_model}`}
              <span className="block text-ink-soft">
                Issued {r.issued_on}
                {r.returned_on && `, returned ${r.returned_on}`}
                {r.note && `. ${r.note}`}
                {r.condition_back && `. On return: ${r.condition_back}`}
              </span>
            </span>
            {r.returned_on ? (
              <Pill tone="soft">Returned</Pill>
            ) : (
              canManage && (
                <button
                  type="button"
                  className={buttonClass}
                  disabled={back.isPending}
                  onClick={() => back.mutate({ issue: r.id })}
                >
                  Mark returned {r.asset.tag}
                </button>
              )
            )}
          </li>
        ))}
      </ul>
      <FormError message={history.error?.message ?? back.error?.message ?? issue.error?.message} />
      {canManage && (
        <form onSubmit={submit} className="mt-3 flex flex-wrap items-end gap-3" noValidate>
          <Field label="Issue equipment">
            <Select value={asset} onChange={(e) => setAsset(e.target.value)}>
              <option value="">Choose from stock</option>
              {available.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.tag} {a.kind} {a.make_model}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Note">
            <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Charger and bag included" />
          </Field>
          <button type="submit" className={buttonClass} disabled={!asset || issue.isPending}>
            Issue
          </button>
        </form>
      )}
    </Panel>
  );
}
