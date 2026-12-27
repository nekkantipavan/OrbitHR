import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import { buttonClass, Field, FormError, inputClass, Panel } from "./Form";
import { Select } from "./ui";

export type Row = Record<string, unknown> & { id: string };
export interface FieldSpec {
  key: string;
  label: string;
  type?: "text" | "date" | "number" | "textarea" | "checkbox";
  /** Choices come from a list on the server, or are fixed. */
  from?: { path: string; label: (row: Row) => string };
  options?: string[];
}
export interface Section {
  title: string;
  path: string;
  fields: FieldSpec[];
  line: (row: Row) => string;
  /** A field of each row that can be changed in place, such as a stage or a status. */
  change?: { key: string; label: string; options: string[] };
  /** A private file kept with each row (PDF, PNG or JPG): served from `<path>/<id>/<name>`. */
  attachment?: { name: string; label: string; has: string };
  canManage: boolean;
  hint?: string;
}

function useList(path: string) {
  return useQuery({
    queryKey: ["records", path],
    queryFn: async () => {
      const body = await api<Row[] | { results: Row[] }>(path);
      return Array.isArray(body) ? body : body.results;
    },
  });
}

/** A list with an add form: enough for simple company records. */
export function RecordSection({ title, path, fields, line, change, attachment, canManage, hint }: Section) {
  const list = useList(path);
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: ["records"] });
  const add = useMutation({ mutationFn: (body: Record<string, unknown>) => api(path, { method: "POST", body }), onSuccess: refresh });
  const patch = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) => api(`${path}/${id}`, { method: "PATCH", body }),
    onSuccess: refresh,
  });
  const upload = useMutation({
    mutationFn: ({ id, file }: { id: string; file: File }) => {
      const body = new FormData();
      body.append("file", file);
      return api(`${path}/${id}/${attachment!.name}`, { method: "POST", body });
    },
    onSuccess: refresh,
  });
  const [form, setForm] = useState<Record<string, string | boolean>>({});
  function submit(e: FormEvent) {
    e.preventDefault();
    // empty boxes are left out, so the server's defaults and messages apply
    add.mutate(Object.fromEntries(Object.entries(form).filter(([, v]) => v !== "")), { onSuccess: () => setForm({}) });
  }
  return (
    <Panel title={title}>
      {hint && <p className="mb-3 text-sm text-ink-soft">{hint}</p>}
      <FormError message={list.error?.message ?? patch.error?.message ?? upload.error?.message} />
      {list.data?.length === 0 && <p className="text-sm text-ink-soft">Nothing here yet.</p>}
      <ul className="divide-y divide-line text-sm">
        {(list.data ?? []).map((row) => (
          <li key={row.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <span className="min-w-0 break-words">{line(row)}</span>
            {attachment && (
              <span className="flex items-center gap-3">
                {Boolean(row[attachment.has]) && (
                  <a className="underline" href={`/api/v1${path}/${row.id}/${attachment.name}`}>
                    {attachment.label}
                  </a>
                )}
                {canManage && (
                  <label className="cursor-pointer underline">
                    {row[attachment.has] ? `Replace ${attachment.label.toLowerCase()}` : `Attach ${attachment.label.toLowerCase()}`}
                    <span className="sr-only"> for {line(row)}</span>
                    <input
                      type="file"
                      accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                      className="sr-only"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) upload.mutate({ id: row.id, file });
                        e.target.value = "";
                      }}
                    />
                  </label>
                )}
              </span>
            )}
            {change && canManage && (
              <Select
                aria-label={`${change.label} of ${line(row)}`}
                value={String(row[change.key])}
                onChange={(e) => patch.mutate({ id: row.id, body: { [change.key]: e.target.value } })}
              >
                {change.options.map((o) => (
                  <option key={o} value={o}>
                    {o.charAt(0).toUpperCase() + o.slice(1)}
                  </option>
                ))}
              </Select>
            )}
          </li>
        ))}
      </ul>
      {canManage && (
        <form onSubmit={submit} className="mt-4 grid gap-3 sm:grid-cols-3" noValidate>
          {fields.map((f) => (
            <Input key={f.key} spec={f} value={form[f.key]} onChange={(v) => setForm({ ...form, [f.key]: v })} />
          ))}
          <div className="sm:col-span-3">
            <button type="submit" className={buttonClass} disabled={add.isPending}>
              Add to {title.toLowerCase()}
            </button>
            <FormError message={add.error?.message} />
          </div>
        </form>
      )}
    </Panel>
  );
}

function Input({ spec, value, onChange }: { spec: FieldSpec; value: string | boolean | undefined; onChange: (v: string | boolean) => void }) {
  const text = typeof value === "string" ? value : "";
  if (spec.from || spec.options) return <Choice spec={spec} value={text} onChange={onChange} />;
  if (spec.type === "checkbox")
    return (
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={value === true} onChange={(e) => onChange(e.target.checked)} />
        {spec.label}
      </label>
    );
  if (spec.type === "textarea")
    return (
      <div className="sm:col-span-3">
        <Field label={spec.label}>
          <textarea rows={4} className={inputClass} value={text} onChange={(e) => onChange(e.target.value)} />
        </Field>
      </div>
    );
  return (
    <Field label={spec.label}>
      <input type={spec.type ?? "text"} className={inputClass} value={text} onChange={(e) => onChange(e.target.value)} />
    </Field>
  );
}

function Choice({ spec, value, onChange }: { spec: FieldSpec; value: string; onChange: (v: string) => void }) {
  const list = useQuery({
    queryKey: ["records", spec.from?.path ?? spec.key],
    enabled: Boolean(spec.from),
    queryFn: async () => {
      const body = await api<Row[] | { results: Row[] }>(spec.from!.path);
      return Array.isArray(body) ? body : body.results;
    },
  });
  const choices = spec.options
    ? spec.options.map((o) => ({ id: o, label: o }))
    : (list.data ?? []).map((r) => ({ id: r.id, label: spec.from!.label(r) }));
  return (
    <Field label={spec.label}>
      <Select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Choose</option>
        {choices.map((c) => (
          <option key={c.id} value={c.id}>
            {c.label}
          </option>
        ))}
      </Select>
    </Field>
  );
}
