import { useState, type FormEvent } from "react";
import { useAddClaim, useAttachReceipt, useClaimAction, useClaims, useMe, usePeople } from "../api/hooks";
import { buttonClass, Field, FormError, inputClass, Panel } from "../components/Form";
import { ExportCsv } from "../components/ExportCsv";
import { CheckCircle2, Clock, Receipt, Wallet } from "lucide-react";
import { PageHeader, Pill, SearchBox, Select, StatCard, Tabs } from "../components/ui";
import { rupees } from "../lib/money";

const TONE = { pending: "warn", approved: "good", paid: "good", rejected: "soft" } as const;

type Filter = "all" | "pending" | "approved" | "rejected" | "paid";

export function Expenses() {
  const [tab, setTab] = useState<Filter>("all");
  const [find, setFind] = useState("");
  const { data: me } = useMe();
  const can = (p: string) => me?.permissions.includes(p) ?? false;
  const claims = useClaims(can("expenses.view"));
  const act = useClaimAction();
  const attach = useAttachReceipt();
  const all = claims.data ?? [];
  const sum = (rows: typeof all) => rows.reduce((t, c) => t + Number(c.amount), 0);
  const by = (s: string) => all.filter((c) => c.status === s);
  const needle = find.trim().toLowerCase();
  const shown = all.filter(
    (c) =>
      (tab === "all" || c.status === tab) &&
      (!needle || `${c.person.employee_code} ${c.person.name} ${c.category} ${c.description}`.toLowerCase().includes(needle)),
  );
  return (
    <div className="max-w-5xl space-y-5">
      <PageHeader title="Expenses" subtitle="Claims are entered here, approved by someone else, then marked paid." />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard index={1} icon={Receipt} title="Total claims" value={all.length} footer={`Claimed ${rupees(String(sum(all)))}`} tint="blue" />
        <StatCard index={2} icon={Clock} title="Awaiting approval" value={by("pending").length} footer={`${rupees(String(sum(by("pending"))))} in review`} tint="sand" />
        <StatCard index={3} icon={CheckCircle2} title="Approved" value={by("approved").length} footer={`${rupees(String(sum(by("approved"))))} pending payout`} tint="mint" />
        <StatCard index={4} icon={Wallet} title="Paid" value={by("paid").length} footer={`${rupees(String(sum(by("paid"))))} paid to staff`} tint="mint" />
      </div>
      {can("expenses.request") && <AddClaim />}
      <Panel title="Claims">
        <FormError message={claims.error?.message ?? act.error?.message ?? attach.error?.message} />
        <Tabs
          tabs={[
            { key: "all", label: "All", count: all.length },
            { key: "pending", label: "Submitted", count: by("pending").length },
            { key: "approved", label: "Approved", count: by("approved").length },
            { key: "rejected", label: "Rejected", count: by("rejected").length },
            { key: "paid", label: "Paid", count: by("paid").length },
          ]}
          active={tab}
          onChange={setTab}
        />
        <div className="my-3 max-w-sm">
          <SearchBox value={find} onChange={setFind} placeholder="Search staff, claim or note" label="Search claims" />
        </div>
        {claims.data && shown.length === 0 && <p className="text-sm text-ink-soft">{all.length === 0 ? "No claims yet." : "No claims match."}</p>}
        <ExportCsv
          name="expense-claims"
          header={["Employee code", "Name", "Spent on", "Category", "Amount", "Status", "For"]}
          rows={shown.map((c) => [c.person.employee_code, c.person.name, c.spent_on, c.category, c.amount, c.status, c.description])}
        />
        <ul className="divide-y divide-line text-sm">
          {shown.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <span>
                <span className="font-medium">
                  {c.person.employee_code} {c.person.name}
                </span>
                <span className="block text-ink-soft">
                  {c.spent_on}, {c.category}, {rupees(c.amount)}
                  {c.description && `: ${c.description}`}
                </span>
              </span>
              <span className="flex flex-wrap items-center gap-3">
                {c.has_receipt && (
                  <a className="underline" href={`/api/v1/expense-claims/${c.id}/receipt`}>
                    Receipt
                  </a>
                )}
                {can("expenses.request") && c.status === "pending" && (
                  <label className="cursor-pointer underline">
                    {c.has_receipt ? "Replace receipt" : "Attach receipt"}
                    <span className="sr-only"> for {c.person.name}</span>
                    <input
                      type="file"
                      accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                      className="sr-only"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) attach.mutate({ id: c.id, file });
                        e.target.value = "";
                      }}
                    />
                  </label>
                )}
                <Pill tone={TONE[c.status]}>{c.status.charAt(0).toUpperCase() + c.status.slice(1)}</Pill>
                {can("expenses.approve") && c.status === "pending" && c.requested_by_id !== me?.id && (
                  <>
                    <button type="button" className="underline" onClick={() => act.mutate({ id: c.id, action: "approve" })}>
                      Approve
                    </button>
                    <button type="button" className="underline" onClick={() => act.mutate({ id: c.id, action: "reject" })}>
                      Reject
                    </button>
                  </>
                )}
                {can("expenses.approve") && c.status === "approved" && (
                  <button type="button" className="underline" onClick={() => act.mutate({ id: c.id, action: "paid" })}>
                    Mark paid
                  </button>
                )}
              </span>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}

function AddClaim() {
  const [search, setSearch] = useState("");
  const people = usePeople(search, 1);
  const add = useAddClaim();
  const [form, setForm] = useState({ person: "", spent_on: "", category: "", amount: "", description: "" });
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  function submit(e: FormEvent) {
    e.preventDefault();
    add.mutate(form, { onSuccess: () => setForm({ ...form, amount: "", description: "" }) });
  }
  return (
    <Panel title="New claim">
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-3" noValidate>
        <Field label="Find employee">
          <input className={inputClass} value={search} onChange={(e) => setSearch(e.target.value)} />
        </Field>
        <Field label="Employee">
          <Select value={form.person} onChange={set("person")}>
            <option value="">Choose</option>
            {(people.data?.results ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.employee_code} {p.full_name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Spent on">
          <input type="date" className={inputClass} value={form.spent_on} onChange={set("spent_on")} />
        </Field>
        <Field label="Category">
          <input className={inputClass} value={form.category} onChange={set("category")} placeholder="Travel" />
        </Field>
        <Field label="Amount">
          <input inputMode="decimal" className={inputClass} value={form.amount} onChange={set("amount")} />
        </Field>
        <Field label="What it was for">
          <input className={inputClass} value={form.description} onChange={set("description")} />
        </Field>
        <div className="sm:col-span-3">
          <button type="submit" className={buttonClass} disabled={add.isPending}>
            Add claim
          </button>
          <FormError message={add.error?.message} />
        </div>
      </form>
    </Panel>
  );
}
