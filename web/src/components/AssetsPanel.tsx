import { useState, type FormEvent } from "react";
import {
  useAddAsset,
  useAssets,
  useIssueAsset,
  usePersonAssets,
  useReturnAsset,
} from "../api/hooks";
import { buttonClass, Field, FormError, inputClass } from "./Form";
import { Pill, Select } from "./ui";

/** Equipment an employee holds, with issue and return. Shown on the employee page and offered right after joining. */
export function AssetsPanel({
  id,
  canManage,
}: {
  id: string;
  canManage: boolean;
}) {
  const history = usePersonAssets(id);
  const stock = useAssets(canManage);
  const issue = useIssueAsset(id);
  const back = useReturnAsset();
  const create = useAddAsset();
  const [fresh, setFresh] = useState({
    tag: "",
    kind: "Laptop",
    make_model: "",
    serial_no: "",
  });
  const [asset, setAsset] = useState("");
  const available = (stock.data ?? []).filter((a) => a.status === "in_stock");
  function submit(e: FormEvent) {
    e.preventDefault();
    issue.mutate({ asset }, { onSuccess: () => setAsset("") });
  }
  function assign(e: FormEvent) {
    e.preventDefault();
    create.mutate(fresh, {
      onSuccess: (made) =>
        issue.mutate(
          { asset: made.id },
          {
            onSuccess: () =>
              setFresh({
                tag: "",
                kind: fresh.kind,
                make_model: "",
                serial_no: "",
              }),
          },
        ),
    });
  }
  const setF =
    (k: keyof typeof fresh) => (e: React.ChangeEvent<HTMLInputElement>) =>
      setFresh({ ...fresh, [k]: e.target.value });
  const rows = history.data ?? [];
  return (
    <section>
      <h2 className="text-base font-semibold">Assets</h2>
      <p className="mt-1 text-sm text-ink-soft">
        Laptops and equipment assigned to this person. Return them here when
        they leave.
      </p>
      {rows.length === 0 && (
        <p className="mt-4 text-sm text-ink-soft">No assets assigned yet.</p>
      )}
      <ul className="mt-2 divide-y divide-line text-sm">
        {rows.map((r) => (
          <li
            key={r.id}
            className="flex flex-wrap items-center justify-between gap-2 py-3"
          >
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
      <FormError
        message={
          history.error?.message ?? back.error?.message ?? issue.error?.message
        }
      />
      {canManage && (
        <>
          <form
            onSubmit={assign}
            className="mt-5 grid gap-3 sm:grid-cols-4"
            noValidate
          >
            <Field label="Asset name or tag">
              <input
                className={inputClass}
                value={fresh.tag}
                onChange={setF("tag")}
                placeholder="MacBook Pro 14"
              />
            </Field>
            <Field label="Type">
              <input
                className={inputClass}
                value={fresh.kind}
                onChange={setF("kind")}
                list="asset-kinds"
              />
              <datalist id="asset-kinds">
                {[
                  "Laptop",
                  "Phone",
                  "ID card",
                  "Access card",
                  "Uniform",
                  "Tools",
                ].map((k) => (
                  <option key={k} value={k} />
                ))}
              </datalist>
            </Field>
            <Field label="Make and model">
              <input
                className={inputClass}
                value={fresh.make_model}
                onChange={setF("make_model")}
              />
            </Field>
            <Field label="Serial">
              <input
                className={inputClass}
                value={fresh.serial_no}
                onChange={setF("serial_no")}
              />
            </Field>
            <div className="sm:col-span-4">
              <button
                type="submit"
                className={buttonClass}
                disabled={
                  !fresh.tag ||
                  !fresh.kind ||
                  create.isPending ||
                  issue.isPending
                }
              >
                Assign asset
              </button>
            </div>
          </form>
          {available.length > 0 && (
            <form
              onSubmit={submit}
              className="mt-4 flex flex-wrap items-end gap-3"
              noValidate
            >
              <Field label="Or issue from stock">
                <Select
                  value={asset}
                  onChange={(e) => setAsset(e.target.value)}
                >
                  <option value="">Choose from stock</option>
                  {available.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.tag} {a.kind} {a.make_model}
                    </option>
                  ))}
                </Select>
              </Field>
              <button
                type="submit"
                className={buttonClass}
                disabled={!asset || issue.isPending}
              >
                Issue
              </button>
            </form>
          )}
          <FormError message={create.error?.message} />
        </>
      )}
    </section>
  );
}
