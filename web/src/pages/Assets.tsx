import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useAddAsset, useAssets, useMe, useRetireAsset } from "../api/hooks";
import { buttonClass, Field, FormError, ghostButtonClass, inputClass, Panel } from "../components/Form";
import { downloadCsv } from "../lib/csv";
import { PageHeader, Pill } from "../components/ui";

const TONE = { in_stock: "good", issued: "warn", retired: "soft" } as const;
const TEXT = { in_stock: "In stock", issued: "Issued", retired: "Retired" } as const;
const EMPTY = { tag: "", kind: "", make_model: "", serial_no: "" };

export function Assets() {
  const { data: me } = useMe();
  const can = (p: string) => me?.permissions.includes(p) ?? false;
  const assets = useAssets(can("assets.view"));
  const add = useAddAsset();
  const retire = useRetireAsset();
  const [form, setForm] = useState(EMPTY);
  const set = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });
  function submit(e: FormEvent) {
    e.preventDefault();
    add.mutate(form, { onSuccess: () => setForm(EMPTY) });
  }
  return (
    <div className="max-w-5xl space-y-5">
      <PageHeader
        title="Equipment"
        subtitle="Laptops, phones, ID cards and tools. Issue them from the employee's page; take them back when they leave."
        actions={
          <button
            type="button"
            className={ghostButtonClass}
            disabled={!assets.data?.length}
            onClick={() =>
              downloadCsv(
                "equipment.csv",
                ["Tag", "Kind", "Make and model", "Serial number", "Status", "With"],
                (assets.data ?? []).map((a) => [a.tag, a.kind, a.make_model, a.serial_no, a.status, a.holder ? `${a.holder.employee_code} ${a.holder.name}` : ""]),
              )
            }
          >
            Export CSV
          </button>
        }
      />
      {can("assets.manage") && (
        <Panel title="Add equipment">
          <form onSubmit={submit} className="flex flex-wrap items-end gap-3" noValidate>
            <Field label="Tag"><input className={inputClass} value={form.tag} onChange={set("tag")} placeholder="LT-001" /></Field>
            <Field label="Kind"><input className={inputClass} value={form.kind} onChange={set("kind")} placeholder="Laptop" /></Field>
            <Field label="Make and model"><input className={inputClass} value={form.make_model} onChange={set("make_model")} /></Field>
            <Field label="Serial number"><input className={inputClass} value={form.serial_no} onChange={set("serial_no")} /></Field>
            <button type="submit" className={buttonClass} disabled={!form.tag || !form.kind || add.isPending}>Add equipment</button>
          </form>
          <FormError message={add.error?.message} />
        </Panel>
      )}
      <Panel title="Register">
        <FormError message={assets.error?.message ?? retire.error?.message} />
        {assets.data?.length === 0 && <p className="text-sm text-ink-soft">No equipment yet.</p>}
        <ul className="divide-y divide-line text-sm">
          {(assets.data ?? []).map((a) => (
            <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <span>
                <span className="font-medium">{a.tag}</span> {a.kind}
                {a.make_model && `, ${a.make_model}`}
                <span className="block text-ink-soft">
                  {a.serial_no && `Serial ${a.serial_no}. `}
                  {a.holder && (
                    <>
                      With <Link className="underline" to={`/employees/${a.holder.id}?tab=equipment`}>{a.holder.employee_code} {a.holder.name}</Link>
                    </>
                  )}
                </span>
              </span>
              <span className="flex items-center gap-3">
                <Pill tone={TONE[a.status]}>{TEXT[a.status]}</Pill>
                {can("assets.manage") && a.status === "in_stock" && (
                  <button type="button" className="underline" onClick={() => retire.mutate(a.id)}>Retire {a.tag}</button>
                )}
              </span>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}
