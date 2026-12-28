import { useState, type FormEvent } from "react";
import { CalendarDays } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  useAddBadge,
  useAddBankAccount,
  useAddContact,
  useAssignSalary,
  useBadges,
  useBankAccounts,
  useChangeJob,
  useContacts,
  useDocuments,
  useLeaveBalances,
  useMe,
  useOrgLists,
  usePeople,
  usePatterns,
  usePayComponents,
  usePerson,
  useRemoveContact,
  useRemoveDocument,
  useReviewDocument,
  useSalary,
  useSalaryStructures,
  useSaveStructure,
  useSetPhoto,
  useShifts,
  useSaveStatutory,
  useStatutory,
  useStopBadge,
  useUpdatePerson,
  useUploadDocument,
} from "../api/hooks";
import type { Contact, Person } from "../api/types";
import { buttonClass, Field, FormError, inputClass, Panel } from "../components/Form";
import { ExitPanel } from "../components/ExitPanel";
import { ChecklistPanel } from "../components/ChecklistPanel";
import { AssetsPanel } from "../components/AssetsPanel";
import { TaxStatement } from "../components/TaxStatement";
import { IdCardPanel } from "../components/IdCardPanel";
import { PortalAccessPanel } from "../components/PortalAccessPanel";
import { LoansPanel } from "../components/LoansPanel";
import { ShiftChip } from "../components/ShiftChip";
import { Avatar, Pill, Tabs } from "../components/ui";
import { rupees } from "../lib/money";

const KIND: Record<Contact["kind"], string> = {
  mobile: "Mobile",
  email: "Email",
  address_current: "Current address",
  address_permanent: "Permanent address",
  emergency: "Emergency contact",
};

const fieldsOf = (error: unknown): Record<string, string> => (error instanceof ApiError ? error.fields : {});

type TabKey = "profile" | "records" | "documents" | "leave" | "attendance" | "payroll" | "portal" | "onboarding" | "idcard";
const STATUS_TONE = { active: "good", notice: "warn", exited: "soft" } as const;
const STATUS_TEXT = { active: "Active", notice: "On notice", exited: "Exited" } as const;

export function EmployeeDetail() {
  const { id = "" } = useParams();
  const { data: me } = useMe();
  const person = usePerson(id);
  const [params, setParams] = useSearchParams();
  const can = (permission: string) => me?.permissions.includes(permission) ?? false;

  if (person.isPending) return <p className="text-sm text-ink-soft">Loading employee</p>;
  if (person.isError || !person.data)
    return (
      <p role="alert" className="text-sm">
        Could not load this employee. <Link to="/employees" className="underline">Back to employees</Link>
      </p>
    );

  const p = person.data;
  const job = p.current_job;
  const tabs: { key: TabKey; label: string }[] = [
    { key: "profile", label: "Profile" },
    ...(can("people.sensitive.view")
      ? [
          { key: "records" as TabKey, label: "Statutory and bank" },
          { key: "documents" as TabKey, label: "Documents" },
        ]
      : []),
    ...(can("leave.view") ? [{ key: "leave" as TabKey, label: "Leave" }] : []),
    ...(can("attendance.view") ? [{ key: "attendance" as TabKey, label: "Attendance" }] : []),
    ...(can("checklists.view") ? [{ key: "onboarding" as TabKey, label: "Onboarding" }] : []),
    ...(can("people.view") ? [{ key: "idcard" as TabKey, label: "ID card" }] : []),
    ...(can("access.manage") ? [{ key: "portal" as TabKey, label: "Portal access" }] : []),
    ...(can("payroll.view") ? [{ key: "payroll" as TabKey, label: "Payroll" }] : []),
  ];
  const asked = params.get("tab") as TabKey | null;
  const tab = tabs.some((t) => t.key === asked) ? (asked as TabKey) : "profile";
  const subtitle = [p.employee_code, job?.designation, job?.department, job?.plant, p.joined_on ? `Joined ${p.joined_on}` : null].filter(Boolean).join(" · ");

  return (
    <div className="max-w-5xl">
      <div className="mb-5 flex items-start gap-4">
        <div className="flex flex-col items-center gap-1">
          <Avatar name={p.full_name} size="lg" photoOf={p.has_photo ? p.id : undefined} />
          {can("people.manage") && <PhotoControls id={id} hasPhoto={Boolean(p.has_photo)} name={p.full_name} />}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight">{p.full_name}</h1>
            <Pill tone={STATUS_TONE[p.status]}>{STATUS_TEXT[p.status]}</Pill>
            {job?.shift && <ShiftChip shift={job.shift} />}
          </div>
          <p className="mt-1 text-sm text-ink-soft">{subtitle}</p>
        </div>
      </div>
      <Tabs tabs={tabs} active={tab} onChange={(key) => setParams(key === "profile" ? {} : { tab: key }, { replace: true })} />

      <div className="[&_section]:rounded-none [&_section]:border-0 [&_section]:border-t [&_section]:border-line [&_section]:bg-transparent [&_section]:px-0 [&_section]:py-7 [&_section:first-child]:border-t-0">
        {tab === "profile" && (
          <>
            <Panel title="Employment record">
              {job ? (
                <dl className="grid gap-x-8 gap-y-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
                  <Fact label="Employee ID" value={p.employee_code} />
                  <Fact label="Designation" value={job.designation} />
                  <Fact label="Plant" value={job.plant} />
                  <Fact label="Department" value={job.department ?? "Not set"} />
                  <Fact
                    label="Shift"
                    value={
                      job.rotation_pattern ? (
                        <>
                          Rotation: {job.rotation_pattern.name}
                          {job.rotation_start && <span className="text-ink-soft">, from the week of {job.rotation_start}</span>}
                        </>
                      ) : job.shift ? (
                        `${job.shift.code}, ${job.shift.name}`
                      ) : (
                        "Not set"
                      )
                    }
                  />
                  <Fact label="Since" value={job.valid_from} />
                  <Fact label="Date of joining" value={p.joined_on ?? "-"} />
                  <Fact label="Probation ends" value={p.probation_ends ?? "-"} />
                  <Fact label="Reports to" value={p.reports_to?.name ?? "-"} />
                  <Fact label="Direct reports" value={p.direct_reports ?? 0} />
                </dl>
              ) : (
                <p className="text-sm text-ink-soft">No job on record yet.</p>
              )}
              <div className="mt-5 flex flex-wrap gap-5 text-sm font-medium">
                {can("attendance.view") && <Link className="underline-offset-4 hover:underline" to={`/attendance/calendar?person=${id}`}>Attendance register</Link>}
                <Link className="underline-offset-4 hover:underline" to="/org-chart">Org chart</Link>
                {can("leave.view") && <Link className="underline-offset-4 hover:underline" to="/settings/leave">Leave rules</Link>}
              </div>
            </Panel>
            {can("people.manage") && <BasicDetailsPanel person={p} />}
            {can("people.manage") && <PersonalDetailsPanel person={p} />}
            {can("people.manage") && can("org.view") && <ChangeJobPanel person={p} canShifts={can("shifts.view")} />}
            <ContactsPanel id={id} canManage={can("people.manage")} />
            {can("assets.view") && <AssetsPanel id={id} canManage={can("assets.manage")} />}
          </>
        )}
        {tab === "records" && (
          <>
            <StatutoryPanel id={id} canManage={can("people.sensitive.manage")} />
            <BankPanel id={id} canManage={can("people.sensitive.manage")} />
          </>
        )}
        {tab === "documents" && <DocumentsPanel id={id} canManage={can("people.sensitive.manage")} />}
        {tab === "leave" && <LeaveBalancesPanel id={id} />}
        {tab === "portal" && <PortalAccessPanel id={id} />}
        {tab === "idcard" && <IdCardPanel person={p} />}
        {tab === "onboarding" && <ChecklistPanel id={id} kind="onboarding" canManage={can("checklists.manage")} />}
        {tab === "attendance" && (
          <>
            <Link to={`/attendance/calendar?person=${id}`} className="inline-flex items-center gap-2 rounded-full border border-line-strong px-4 py-2.5 text-sm font-medium hover:bg-wash">
              <CalendarDays size={16} aria-hidden /> Open attendance calendar
            </Link>
            <BadgesPanel id={id} canManage={can("attendance.manage")} />
          </>
        )}
        {tab === "payroll" && (
          <div className="space-y-5">
            <SalaryPanel id={id} canManage={can("payroll.manage")} />
            <LoansPanel id={id} canManage={can("payroll.manage")} />
            <TaxStatement path={`/people/${id}/tax-statement`} />
          </div>
        )}
        {tab === "profile" && <ExitPanel id={id} canManage={can("people.manage")} canSeePay={can("payroll.view")} />}
        {tab === "profile" && can("checklists.view") && p.status !== "active" && (
          <ChecklistPanel id={id} kind="offboarding" canManage={can("checklists.manage")} />
        )}
      </div>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-semibold uppercase tracking-wide text-ink-soft">{label}</dt>
      <dd className="mt-1 font-medium">{value}</dd>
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
  const [draft, setDraft] = useState<Partial<Record<"pan" | "uan" | "pf_number" | "esi_number" | "aadhaar_name" | "aadhaar_dob", string>>>({});
  const errors = fieldsOf(save.error);
  const value = (key: "pan" | "uan" | "pf_number" | "esi_number" | "aadhaar_name" | "aadhaar_dob") => draft[key] ?? data.data?.[key] ?? "";
  const set = (key: "pan" | "uan" | "pf_number" | "esi_number" | "aadhaar_name" | "aadhaar_dob") => (e: React.ChangeEvent<HTMLInputElement>) =>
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
          <Field label="Name as on Aadhaar" error={errors.aadhaar_name}>
            <input className={inputClass} value={value("aadhaar_name")} onChange={set("aadhaar_name")} readOnly={!canManage} />
          </Field>
          <Field label="Date of birth as on Aadhaar" error={errors.aadhaar_dob}>
            <input type="date" className={inputClass} value={value("aadhaar_dob")} onChange={set("aadhaar_dob")} readOnly={!canManage} />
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
  const review = useReviewDocument(id);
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
            <Pill tone={d.review_status === "verified" ? "good" : d.review_status === "rejected" ? "danger" : "warn"}>
              {d.review_status === "verified" ? "Verified" : d.review_status === "rejected" ? "Rejected" : "To check"}
            </Pill>
            {d.review_status === "rejected" && d.review_note && <span className="text-danger">{d.review_note}</span>}
            {canManage && d.review_status !== "verified" && (
              <button type="button" className="text-sm underline" onClick={() => review.mutate({ documentId: d.id, decision: "verified" })} aria-label={`Verify ${d.title}`}>
                Verify
              </button>
            )}
            {canManage && d.review_status === "pending" && (
              <button
                type="button"
                className="text-sm text-danger underline"
                aria-label={`Reject ${d.title}`}
                onClick={() => {
                  const note = window.prompt("Why is this rejected?");
                  if (note?.trim()) review.mutate({ documentId: d.id, decision: "rejected", note });
                }}
              >
                Reject
              </button>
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

function BasicDetailsPanel({ person }: { person: Person }) {
  const update = useUpdatePerson(person.id);
  const initial = {
    employee_code: person.employee_code,
    first_name: person.first_name,
    last_name: person.last_name,
    date_of_birth: person.date_of_birth ?? "",
    gender: person.gender ?? "",
    joined_on: person.joined_on ?? "",
    probation_ends: person.probation_ends ?? "",
  };
  const [boss, setBoss] = useState({ id: person.reports_to?.id ?? "", text: person.reports_to?.name ?? "" });
  const found = usePeople(boss.text.length >= 2 && !boss.id ? boss.text : "", 1);
  const [form, setForm] = useState(initial);
  const [saved, setSaved] = useState(false);
  const errors = fieldsOf(update.error);
  const set = (key: keyof typeof initial) => ({
    value: form[key],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
      setSaved(false);
      setForm({ ...form, [key]: e.target.value });
    },
  });

  return (
    <Panel title="Basic details">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          // empty dates must be sent as null: the server does not accept ""
          update.mutate(
            {
              ...form,
              date_of_birth: form.date_of_birth || null,
              joined_on: form.joined_on || null,
              probation_ends: form.probation_ends || null,
              reports_to: boss.id || null,
            },
            { onSuccess: () => setSaved(true) },
          );
        }}
        className="grid gap-3 sm:grid-cols-2"
        noValidate
      >
        <Field label="Employee code" error={errors.employee_code}>
          <input className={inputClass} {...set("employee_code")} />
        </Field>
        <span className="hidden sm:block" />
        <Field label="First name" error={errors.first_name}>
          <input className={inputClass} {...set("first_name")} />
        </Field>
        <Field label="Last name" error={errors.last_name}>
          <input className={inputClass} {...set("last_name")} />
        </Field>
        <Field label="Probation ends" error={errors.probation_ends}>
          <input type="date" className={inputClass} {...set("probation_ends")} />
        </Field>
        <Field label="Reports to" error={errors.reports_to}>
          <input
            className={inputClass}
            list="boss-options"
            placeholder="Type a name or code"
            value={boss.text}
            onChange={(e) => {
              const text = e.target.value;
              const match = found.data?.results.find((r) => `${r.employee_code} ${r.full_name}` === text);
              setSaved(false);
              setBoss({ id: match?.id ?? "", text });
            }}
          />
          <datalist id="boss-options">
            {(found.data?.results ?? []).map((r) => (
              <option key={r.id} value={`${r.employee_code} ${r.full_name}`} />
            ))}
          </datalist>
        </Field>
        <Field label="Date of birth" error={errors.date_of_birth}>
          <input type="date" className={inputClass} {...set("date_of_birth")} />
        </Field>
        <Field label="Gender" error={errors.gender}>
          <select className={inputClass} {...set("gender")}>
            <option value="">Not set</option>
            <option value="female">Female</option>
            <option value="male">Male</option>
            <option value="other">Other</option>
          </select>
        </Field>
        <Field label="Joined on" error={errors.joined_on}>
          <input type="date" className={inputClass} {...set("joined_on")} />
        </Field>
        <div className="sm:col-span-2">
          <button type="submit" disabled={update.isPending} className={buttonClass}>
            Save details
          </button>
          {saved && <span role="status" className="ml-3 text-sm text-ink-soft">Saved</span>}
          {update.isError && !Object.keys(errors).length && <FormError message={update.error.message} />}
        </div>
      </form>
    </Panel>
  );
}

function ChangeJobPanel({ person, canShifts }: { person: Person; canShifts: boolean }) {
  const change = useChangeJob(person.id);
  const { units, designations, plants } = useOrgLists(true);
  const shifts = useShifts(canShifts).data?.filter((x) => x.is_active) ?? [];
  const patterns = usePatterns(canShifts).data?.filter((x) => x.is_active) ?? [];
  const empty = {
    effective_from: "",
    designation: "",
    plant: "",
    org_unit: "",
    schedule: "", // "", "fixed" or "rotation"
    shift: "",
    rotation_pattern: "",
    rotation_start: "",
  };
  const [form, setForm] = useState(empty);
  const [saved, setSaved] = useState(false);
  const errors = fieldsOf(change.error);
  const set = (key: keyof typeof empty) => ({
    value: form[key],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
      setSaved(false);
      setForm({ ...form, [key]: e.target.value, ...(key === "plant" ? { org_unit: "" } : {}) });
    },
  });
  const departments = units.filter((u) => u.plant === form.plant);

  return (
    <Panel title="Change job">
      <p className="mb-3 text-sm text-ink-soft">
        Starts a new job period on the date you pick. The current one ends that day and stays in the history.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const { schedule, shift, rotation_pattern, rotation_start, ...job } = form;
          change.mutate(
            {
              ...job,
              org_unit: form.org_unit || null,
              ...(schedule === "fixed" ? { shift: shift || null } : {}),
              ...(schedule === "rotation" ? { rotation_pattern: rotation_pattern || null, rotation_start: rotation_start || null } : {}),
            },
            {
              onSuccess: () => {
                setForm(empty);
                setSaved(true);
              },
            },
          );
        }}
        className="grid gap-3 sm:grid-cols-2"
        noValidate
      >
        <Field label="Effective from" error={errors.effective_from}>
          <input type="date" className={inputClass} {...set("effective_from")} />
        </Field>
        <Field label="Designation" error={errors.designation}>
          <select className={inputClass} {...set("designation")}>
            <option value="">Choose</option>
            {designations.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Plant" error={errors.plant}>
          <select className={inputClass} {...set("plant")}>
            <option value="">Choose</option>
            {plants.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Department (optional)" error={errors.org_unit}>
          <select className={inputClass} {...set("org_unit")} disabled={!form.plant}>
            <option value="">Not set</option>
            {departments.map((u) => (
              <option key={u.id} value={u.id}>
                {u.name}
              </option>
            ))}
          </select>
        </Field>
        {canShifts && (
          <Field label="Shift schedule" error={errors.shift}>
            <select className={inputClass} {...set("schedule")}>
              <option value="">Not set</option>
              <option value="fixed">One fixed shift</option>
              <option value="rotation">Rotation pattern</option>
            </select>
          </Field>
        )}
        {form.schedule === "fixed" && (
          <Field label="Shift" error={errors.shift}>
            <select className={inputClass} {...set("shift")}>
              <option value="">Choose</option>
              {shifts.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.code}, {x.name}
                </option>
              ))}
            </select>
          </Field>
        )}
        {form.schedule === "rotation" && (
          <>
            <Field label="Rotation pattern" error={errors.rotation_pattern}>
              <select className={inputClass} {...set("rotation_pattern")}>
                <option value="">Choose</option>
                {patterns.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.name} ({x.step_shifts.map((st) => st.code).join(", ")})
                  </option>
                ))}
              </select>
            </Field>
            <Field label="First week of the pattern" error={errors.rotation_start}>
              <input type="date" className={inputClass} {...set("rotation_start")} />
            </Field>
          </>
        )}
        <div className="sm:col-span-2">
          <button type="submit" disabled={change.isPending} className={buttonClass}>
            Change job
          </button>
          {saved && <span role="status" className="ml-3 text-sm text-ink-soft">Job changed</span>}
          {change.isError && !Object.keys(errors).length && <FormError message={change.error.message} />}
        </div>
      </form>
    </Panel>
  );
}

function BadgesPanel({ id, canManage }: { id: string; canManage: boolean }) {
  const badges = useBadges(id, true);
  const add = useAddBadge(id);
  const stop = useStopBadge(id);
  const [badge, setBadge] = useState("");
  const errors = fieldsOf(add.error);
  function submit(e: FormEvent) {
    e.preventDefault();
    add.mutate(badge, { onSuccess: () => setBadge("") });
  }
  return (
    <Panel title="Attendance badges">
      {badges.data?.length === 0 && <p className="text-sm text-ink-soft">No badge on file, so punches cannot be matched to this person.</p>}
      <ul className="divide-y divide-line text-sm">
        {badges.data?.map((b) => (
          <li key={b.id} className="flex flex-wrap items-center gap-x-3 py-2">
            <span className="font-medium tabular-nums">{b.badge_id}</span>
            {!b.is_active && <span className="text-ink-soft">Stopped</span>}
            {canManage && b.is_active && (
              <button type="button" className="ml-auto text-action underline" onClick={() => stop.mutate(b.id)}>
                Stop {b.badge_id}
              </button>
            )}
          </li>
        ))}
      </ul>
      {canManage && (
        <form onSubmit={submit} className="mt-3 flex flex-wrap items-end gap-3" noValidate>
          <Field label="Badge or card number" error={errors.badge_id}>
            <input className={inputClass} value={badge} onChange={(e) => setBadge(e.target.value)} />
          </Field>
          <button type="submit" className={buttonClass} disabled={add.isPending}>
            Add badge
          </button>
        </form>
      )}
    </Panel>
  );
}

function LeaveBalancesPanel({ id }: { id: string }) {
  const balances = useLeaveBalances(id, true);
  return (
    <Panel title="Leave balances this year">
      {balances.data?.length === 0 && <p className="text-sm text-ink-soft">No leave types are set up yet.</p>}
      <ul className="divide-y divide-line text-sm tabular-nums">
        {balances.data?.map((b) => (
          <li key={b.leave_type.id} className="flex flex-wrap items-baseline gap-x-4 py-2">
            <span className="font-medium">{b.leave_type.name}</span>
            <span className="text-ink-soft">
              {b.remaining === null ? "No yearly limit" : `${b.remaining} left of ${b.quota}`}, {b.used} taken
              {b.pending !== "0.0" ? `, ${b.pending} waiting` : ""}
            </span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function SalaryPanel({ id, canManage }: { id: string; canManage: boolean }) {
  const salary = useSalary(id, true);
  const components = usePayComponents(canManage);
  const assign = useAssignSalary(id);
  const structures = useSalaryStructures(canManage);
  const saveStructure = useSaveStructure();
  const [structureName, setStructureName] = useState("");
  const [from, setFrom] = useState("");
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const [flags, setFlags] = useState({ pf_applicable: true, esi_applicable: true, pt_applicable: true });
  const active = (components.data ?? []).filter((c) => c.is_active);

  function submit(e: FormEvent) {
    e.preventDefault();
    const lines = active.filter((c) => amounts[c.id]).map((c) => ({ component: c.id, amount: amounts[c.id] }));
    assign.mutate({ valid_from: from, lines, ...flags }, { onSuccess: () => setAmounts({}) });
  }

  return (
    <Panel title="Salary">
      {salary.data?.length === 0 && <p className="text-sm text-ink-soft">No salary set yet.</p>}
      <ul className="divide-y divide-line text-sm">
        {salary.data?.map((a) => (
          <li key={a.id} className="py-2">
            <p className="font-medium">
              From {a.valid_from}
              {a.valid_to ? ` to ${a.valid_to}` : ", current"}: {rupees(a.monthly_gross)} a month
            </p>
            <p className="text-ink-soft tabular-nums">
              {a.lines.map((l) => `${l.component.name} ${rupees(l.amount)}`).join(", ")}
              {!a.pf_applicable && ", no Provident Fund"}
              {!a.esi_applicable && ", no ESI"}
              {!a.pt_applicable && ", no Professional Tax"}
            </p>
          </li>
        ))}
      </ul>
      {canManage && (
        <form onSubmit={submit} className="mt-4 grid gap-3 sm:grid-cols-3" noValidate>
          <Field label="Salary from">
            <input type="date" className={inputClass} value={from} onChange={(e) => setFrom(e.target.value)} />
          </Field>
          {(structures.data ?? []).length > 0 && (
            <Field label="Start from a structure">
              <select
                className={inputClass}
                value=""
                onChange={(e) => {
                  const s = structures.data?.find((x) => x.id === e.target.value);
                  if (!s) return;
                  setAmounts(Object.fromEntries(s.lines.map((l) => [l.component.id, l.amount])));
                  setFlags({ pf_applicable: s.pf_applicable, esi_applicable: s.esi_applicable, pt_applicable: s.pt_applicable });
                }}
              >
                <option value="">Choose</option>
                {structures.data?.map((s) => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </select>
            </Field>
          )}
          {active.map((c) => (
            <Field key={c.id} label={`Amount for ${c.name}`}>
              <input inputMode="decimal" className={inputClass} value={amounts[c.id] ?? ""} onChange={(e) => setAmounts({ ...amounts, [c.id]: e.target.value })} />
            </Field>
          ))}
          <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm sm:col-span-3">
            {(
              [
                ["pf_applicable", "Provident Fund applies"],
                ["esi_applicable", "ESI applies"],
                ["pt_applicable", "Professional Tax applies"],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className="flex items-center gap-2">
                <input type="checkbox" checked={flags[key]} onChange={(e) => setFlags({ ...flags, [key]: e.target.checked })} />
                {label}
              </label>
            ))}
          </div>
          <div className="sm:col-span-3">
            <button type="submit" className={buttonClass} disabled={assign.isPending}>
              Save salary
            </button>
            <FormError message={assign.error?.message} />
          </div>
          <div className="flex flex-wrap items-end gap-2 sm:col-span-3">
            <Field label="Save these amounts as a structure">
              <input className={inputClass} value={structureName} placeholder="Operator grade A" onChange={(e) => setStructureName(e.target.value)} />
            </Field>
            <button
              type="button"
              className={buttonClass}
              disabled={!structureName.trim() || saveStructure.isPending}
              onClick={() =>
                saveStructure.mutate(
                  { name: structureName, ...flags, lines: active.filter((c) => amounts[c.id]).map((c) => ({ component: c.id, amount: amounts[c.id] })) },
                  { onSuccess: () => setStructureName("") },
                )
              }
            >
              Save structure
            </button>
          </div>
          <FormError message={saveStructure.error?.message} />
        </form>
      )}
    </Panel>
  );
}

const PERSONAL: { key: string; label: string; wide?: boolean; type?: string; options?: string[] }[] = [
  { key: "middle_name", label: "Middle name" },
  { key: "display_name", label: "Display name" },
  { key: "work_email", label: "Work email", type: "email" },
  { key: "work_phone", label: "Work phone" },
  { key: "marital_status", label: "Marital status", options: ["single", "married", "other"] },
  { key: "nationality", label: "Nationality" },
  { key: "mother_tongue", label: "Mother tongue" },
  { key: "home_state", label: "Home state" },
  { key: "tshirt_size", label: "T-shirt size", options: ["XS", "S", "M", "L", "XL", "XXL"] },
  { key: "personal_email", label: "Personal email", type: "email" },
  { key: "current_address", label: "Current address", wide: true },
  { key: "permanent_address", label: "Permanent address", wide: true },
  { key: "previous_job_title", label: "Previous job title" },
  { key: "interests", label: "Interests" },
  { key: "professional_summary", label: "Professional summary", wide: true },
];

function PersonalDetailsPanel({ person }: { person: Person }) {
  const update = useUpdatePerson(person.id);
  const start = Object.fromEntries(PERSONAL.map((f) => [f.key, ((person as unknown as Record<string, string | undefined>)[f.key]) ?? ""]));
  const [form, setForm] = useState<Record<string, string>>(start);
  const [saved, setSaved] = useState(false);
  const errors = fieldsOf(update.error);
  return (
    <Panel title="Personal details">
      <p className="-mt-2 mb-3 text-sm text-ink-soft">Work contact, personal background and addresses.</p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          update.mutate(form, { onSuccess: () => setSaved(true) });
        }}
        className="grid gap-3 sm:grid-cols-2"
        noValidate
      >
        {PERSONAL.map((f) => (
          <div key={f.key} className={f.wide ? "sm:col-span-2" : ""}>
            <Field label={f.label} error={errors[f.key]}>
              {f.options ? (
                <select
                  className={inputClass}
                  value={form[f.key]}
                  onChange={(e) => {
                    setSaved(false);
                    setForm({ ...form, [f.key]: e.target.value });
                  }}
                >
                  <option value="">Not set</option>
                  {f.options.map((o) => (
                    <option key={o} value={o}>
                      {o}
                    </option>
                  ))}
                </select>
              ) : f.wide ? (
                <textarea
                  rows={3}
                  className={`${inputClass} rounded-2xl`}
                  value={form[f.key]}
                  onChange={(e) => {
                    setSaved(false);
                    setForm({ ...form, [f.key]: e.target.value });
                  }}
                />
              ) : (
                <input
                  type={f.type ?? "text"}
                  className={inputClass}
                  value={form[f.key]}
                  onChange={(e) => {
                    setSaved(false);
                    setForm({ ...form, [f.key]: e.target.value });
                  }}
                />
              )}
            </Field>
          </div>
        ))}
        <div className="flex items-center gap-3 sm:col-span-2">
          <button type="submit" className={buttonClass} disabled={update.isPending}>
            Save personal details
          </button>
          {saved && <span className="text-sm text-ink-soft">Saved</span>}
        </div>
      </form>
      <FormError message={update.error && !Object.keys(errors).length ? update.error.message : undefined} />
    </Panel>
  );
}

function PhotoControls({ id, hasPhoto, name }: { id: string; hasPhoto: boolean; name: string }) {
  const set = useSetPhoto(id);
  return (
    <div className="text-center text-xs">
      <label className="cursor-pointer underline">
        {hasPhoto ? "Change photo" : "Add photo"}
        <span className="sr-only"> for {name}</span>
        <input
          type="file"
          accept="image/png,image/jpeg"
          className="sr-only"
          aria-label={`Photo file for ${name}`}
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) set.mutate(file);
            e.target.value = "";
          }}
        />
      </label>
      {hasPhoto && (
        <button type="button" className="ml-2 text-danger underline" onClick={() => set.mutate(null)}>
          Remove<span className="sr-only"> photo of {name}</span>
        </button>
      )}
      {set.error && (
        <p role="alert" className="mt-1 max-w-32 text-danger">
          {set.error.message}
        </p>
      )}
    </div>
  );
}
