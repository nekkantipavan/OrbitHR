import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  useAddBankAccount,
  useAddContact,
  useBankAccounts,
  useContacts,
  useDocuments,
  useMe,
  usePerson,
  useRemoveContact,
  useRemoveDocument,
  useSaveStatutory,
  useStatutory,
  useUploadDocument,
} from "../api/hooks";
import type { Contact } from "../api/types";
import { buttonClass, Field, FormError, inputClass, Panel } from "../components/Form";
import { ShiftChip } from "../components/ShiftChip";

const KIND: Record<Contact["kind"], string> = {
  mobile: "Mobile",
  email: "Email",
  address_current: "Current address",
  address_permanent: "Permanent address",
  emergency: "Emergency contact",
};

const fieldsOf = (error: unknown): Record<string, string> => (error instanceof ApiError ? error.fields : {});

export function EmployeeDetail() {
  const { id = "" } = useParams();
  const { data: me } = useMe();
  const person = usePerson(id);
  const can = (permission: string) => me?.permissions.includes(permission) ?? false;

  if (person.isPending) return <p className="text-sm text-ink-soft">Loading employee</p>;
  if (person.isError || !person.data)
    return (
      <p role="alert" className="text-sm">
        Could not load this employee. <Link to="/employees" className="text-action underline">Back to employees</Link>
      </p>
    );

  const p = person.data;
  const job = p.current_job;
  return (
    <div className="max-w-3xl space-y-4">
      <Link to="/employees" className="text-sm text-action hover:underline">
        All employees
      </Link>
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-bold tracking-tight">{p.full_name}</h1>
        <span className="tabular-nums text-ink-soft">{p.employee_code}</span>
        <ShiftChip shift={job?.default_shift} />
      </header>

      <Panel title="Current job">
        {job ? (
          <dl className="grid grid-cols-[8rem_1fr] gap-y-1 text-sm">
            <dt className="text-ink-soft">Designation</dt>
            <dd>{job.designation}</dd>
            <dt className="text-ink-soft">Plant</dt>
            <dd>{job.plant}</dd>
            <dt className="text-ink-soft">Department</dt>
            <dd>{job.department ?? "Not set"}</dd>
            <dt className="text-ink-soft">Since</dt>
            <dd>{job.valid_from}</dd>
          </dl>
        ) : (
          <p className="text-sm text-ink-soft">No job on record yet.</p>
        )}
      </Panel>

      <ContactsPanel id={id} canManage={can("people.manage")} />
      {can("people.sensitive.view") && <StatutoryPanel id={id} canManage={can("people.sensitive.manage")} />}
      {can("people.sensitive.view") && <BankPanel id={id} canManage={can("people.sensitive.manage")} />}
      {can("people.sensitive.view") && <DocumentsPanel id={id} canManage={can("people.sensitive.manage")} />}
    </div>
  );
}

function ContactsPanel({ id, canManage }: { id: string; canManage: boolean }) {
  const contacts = useContacts(id);
  const add = useAddContact(id);
  const remove = useRemoveContact(id);
  const [form, setForm] = useState<{ kind: Contact["kind"]; value: string; contact_name: string; relation: string }>({
    kind: "mobile",
    value: "",
    contact_name: "",
    relation: "",
  });
  const emergency = form.kind === "emergency";

  const submit = (e: FormEvent) => {
    e.preventDefault();
    add.mutate(form, { onSuccess: () => setForm({ ...form, value: "", contact_name: "", relation: "" }) });
  };
  const errors = fieldsOf(add.error);

  return (
    <Panel title="Contacts">
      {contacts.data?.length === 0 && <p className="text-sm text-ink-soft">No contacts yet.</p>}
      <ul className="divide-y divide-line text-sm">
        {contacts.data?.map((c) => (
          <li key={c.id} className="flex items-center justify-between gap-3 py-2">
            <span>
              <span className="text-ink-soft">{KIND[c.kind]}: </span>
              {c.contact_name && `${c.contact_name}${c.relation ? ` (${c.relation})` : ""}, `}
              {c.value}
            </span>
            {canManage && (
              <button type="button" onClick={() => remove.mutate(c.id)} className="text-action hover:underline">
                Remove
              </button>
            )}
          </li>
        ))}
      </ul>
      {canManage && (
        <form onSubmit={submit} className="mt-4 grid gap-3 sm:grid-cols-2" noValidate>
          <Field label="Type">
            <select className={inputClass} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as Contact["kind"] })}>
              {Object.entries(KIND).map(([value, text]) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </select>
          </Field>
          <Field label={emergency ? "Phone number" : "Value"} error={errors.value}>
            <input className={inputClass} value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} />
          </Field>
          {emergency && (
            <>
              <Field label="Contact name" error={errors.contact_name}>
                <input className={inputClass} value={form.contact_name} onChange={(e) => setForm({ ...form, contact_name: e.target.value })} />
              </Field>
              <Field label="Relation">
                <input className={inputClass} value={form.relation} onChange={(e) => setForm({ ...form, relation: e.target.value })} />
              </Field>
            </>
          )}
          <div className="sm:col-span-2">
            <button type="submit" disabled={add.isPending} className={buttonClass}>
              Add contact
            </button>
            {add.isError && !Object.keys(errors).length && <FormError message={add.error.message} />}
          </div>
        </form>
      )}
    </Panel>
  );
}

function StatutoryPanel({ id, canManage }: { id: string; canManage: boolean }) {
  const data = useStatutory(id, true);
  const save = useSaveStatutory(id);
  const [draft, setDraft] = useState<Partial<Record<"pan" | "uan" | "pf_number" | "esi_number", string>>>({});
  const errors = fieldsOf(save.error);
  const value = (key: "pan" | "uan" | "pf_number" | "esi_number") => draft[key] ?? data.data?.[key] ?? "";
  const set = (key: "pan" | "uan" | "pf_number" | "esi_number") => (e: React.ChangeEvent<HTMLInputElement>) =>
    setDraft({ ...draft, [key]: e.target.value });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(draft, { onSuccess: () => setDraft({}) });
  };

  return (
    <Panel title="Statutory numbers">
      {data.isPending ? (
        <p className="text-sm text-ink-soft">Loading</p>
      ) : (
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2" noValidate>
          <Field label="PAN" error={errors.pan}>
            <input className={inputClass} value={value("pan")} onChange={set("pan")} readOnly={!canManage} />
          </Field>
          <Field label="UAN" error={errors.uan}>
            <input className={inputClass} value={value("uan")} onChange={set("uan")} readOnly={!canManage} />
          </Field>
          <Field label="PF number" error={errors.pf_number}>
            <input className={inputClass} value={value("pf_number")} onChange={set("pf_number")} readOnly={!canManage} />
          </Field>
          <Field label="ESI number" error={errors.esi_number}>
            <input className={inputClass} value={value("esi_number")} onChange={set("esi_number")} readOnly={!canManage} />
          </Field>
          {canManage && (
            <div className="sm:col-span-2">
              <button type="submit" disabled={save.isPending || !Object.keys(draft).length} className={buttonClass}>
                Save numbers
              </button>
              {save.isSuccess && !Object.keys(draft).length && <span className="ml-3 text-sm text-ink-soft">Saved</span>}
            </div>
          )}
        </form>
      )}
    </Panel>
  );
}

function BankPanel({ id, canManage }: { id: string; canManage: boolean }) {
  const accounts = useBankAccounts(id, true);
  const add = useAddBankAccount(id);
  const empty = { holder_name: "", bank_name: "", account_number: "", ifsc: "", is_primary: false };
  const [form, setForm] = useState(empty);
  const errors = fieldsOf(add.error);
  const text = (key: "holder_name" | "bank_name" | "account_number" | "ifsc") => ({
    value: form[key],
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: e.target.value }),
  });

  return (
    <Panel title="Bank accounts">
      {accounts.data?.length === 0 && <p className="text-sm text-ink-soft">No bank account yet.</p>}
      <ul className="divide-y divide-line text-sm">
        {accounts.data?.map((a) => (
          <li key={a.id} className="py-2">
            {a.bank_name}, {a.holder_name}, <span className="tabular-nums">{a.account_number_masked}</span>, {a.ifsc}
            {a.is_primary && <span className="ml-2 rounded-control bg-paper px-2 py-0.5 text-xs">Primary</span>}
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-ink-soft">Full account numbers are never shown after saving.</p>
      {canManage && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            add.mutate(form, { onSuccess: () => setForm(empty) });
          }}
          className="mt-4 grid gap-3 sm:grid-cols-2"
          noValidate
        >
          <Field label="Account holder" error={errors.holder_name}>
            <input className={inputClass} {...text("holder_name")} />
          </Field>
          <Field label="Bank name" error={errors.bank_name}>
            <input className={inputClass} {...text("bank_name")} />
          </Field>
          <Field label="Account number" error={errors.account_number}>
            <input className={inputClass} inputMode="numeric" autoComplete="off" {...text("account_number")} />
          </Field>
          <Field label="IFSC" error={errors.ifsc}>
            <input className={inputClass} {...text("ifsc")} />
          </Field>
          <label className="flex items-center gap-2 text-sm sm:col-span-2">
            <input type="checkbox" checked={form.is_primary} onChange={(e) => setForm({ ...form, is_primary: e.target.checked })} />
            Use for salary
          </label>
          <div className="sm:col-span-2">
            <button type="submit" disabled={add.isPending} className={buttonClass}>
              Add bank account
            </button>
            {add.isError && !Object.keys(errors).length && <FormError message={add.error.message} />}
          </div>
        </form>
      )}
    </Panel>
  );
}

const DOC_TYPES: Record<string, string> = {
  offer_letter: "Offer letter",
  appointment_letter: "Appointment letter",
  id_proof: "ID proof",
  address_proof: "Address proof",
  education: "Education certificate",
  experience: "Experience letter",
  medical: "Medical or fitness certificate",
  other: "Other",
};

const sizeText = (bytes: number) => (bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`);

function DocumentsPanel({ id, canManage }: { id: string; canManage: boolean }) {
  const documents = useDocuments(id, true);
  const upload = useUploadDocument(id);
  const remove = useRemoveDocument(id);
  const [form, setForm] = useState({ doc_type: "offer_letter", title: "", expires_on: "" });
  const [file, setFile] = useState<File | null>(null);
  const errors = fieldsOf(upload.error);

  function submit(e: FormEvent) {
    e.preventDefault();
    const body = new FormData();
    body.append("doc_type", form.doc_type);
    body.append("title", form.title);
    if (form.expires_on) body.append("expires_on", form.expires_on);
    if (file) body.append("file", file);
    upload.mutate(body, {
      onSuccess: () => {
        setForm({ doc_type: "offer_letter", title: "", expires_on: "" });
        setFile(null);
      },
    });
  }

  return (
    <Panel title="Documents">
      {documents.data?.length === 0 && <p className="text-sm text-ink-soft">No documents yet.</p>}
      <ul className="divide-y divide-line text-sm">
        {documents.data?.map((d) => (
          <li key={d.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
            <a className="font-medium text-action underline" href={`/api/v1/people/${id}/documents/${d.id}/download`}>
              {d.title}
            </a>
            <span className="text-ink-soft">
              {DOC_TYPES[d.doc_type] ?? d.doc_type}, {sizeText(d.size)}
            </span>
            {d.expires_on && (
              <span className={d.is_expired ? "text-danger" : "text-ink-soft"}>
                {d.is_expired ? "Expired" : "Valid until"} {d.expires_on}
              </span>
            )}
            {canManage && (
              <button
                type="button"
                className="ml-auto text-sm text-danger underline"
                onClick={() => remove.mutate(d.id)}
                aria-label={`Remove ${d.title}`}
              >
                Remove
              </button>
            )}
          </li>
        ))}
      </ul>
      {canManage && (
        <form onSubmit={submit} className="mt-4 grid gap-3 sm:grid-cols-2" noValidate>
          <Field label="Document type" error={errors.doc_type}>
            <select className={inputClass} value={form.doc_type} onChange={(e) => setForm({ ...form, doc_type: e.target.value })}>
              {Object.entries(DOC_TYPES).map(([value, name]) => (
                <option key={value} value={value}>
                  {name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Title" error={errors.title}>
            <input className={inputClass} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          </Field>
          <Field label="Valid until (optional)" error={errors.expires_on}>
            <input type="date" className={inputClass} value={form.expires_on} onChange={(e) => setForm({ ...form, expires_on: e.target.value })} />
          </Field>
          <Field label="File (PDF, PNG or JPG, up to 5 MB)" error={errors.file}>
            <input type="file" accept=".pdf,.png,.jpg,.jpeg" className={inputClass} onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </Field>
          <div className="sm:col-span-2">
            <button type="submit" disabled={upload.isPending} className={buttonClass}>
              Upload document
            </button>
            {upload.isError && !Object.keys(errors).length && <FormError message={upload.error.message} />}
          </div>
        </form>
      )}
    </Panel>
  );
}
