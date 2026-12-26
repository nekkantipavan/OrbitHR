import { useState, type FormEvent } from "react";
import { useCancelLoan, useGiveLoan, useLoans } from "../api/hooks";
import { rupees } from "../lib/money";
import { buttonClass, Field, FormError, inputClass, Panel } from "./Form";
import { Pill } from "./ui";

const STATUS = { active: "Being repaid", repaid: "Repaid", cancelled: "Stopped" } as const;

export function LoansPanel({ id, canManage }: { id: string; canManage: boolean }) {
  const loans = useLoans(id);
  const give = useGiveLoan(id);
  const cancel = useCancelLoan(id);
  const [amount, setAmount] = useState("");
  const [instalment, setInstalment] = useState("");
  const [month, setMonth] = useState("");
  const [note, setNote] = useState("");
  function submit(e: FormEvent) {
    e.preventDefault();
    give.mutate(
      { amount, instalment, starts_on: month ? `${month}-01` : "", note },
      {
        onSuccess: () => {
          setAmount("");
          setInstalment("");
          setNote("");
        },
      },
    );
  }
  return (
    <Panel title="Loans and advances">
      {loans.data?.length === 0 && <p className="text-sm text-ink-soft">No loans or advances.</p>}
      <ul className="divide-y divide-line text-sm">
        {(loans.data ?? []).map((x) => (
          <li key={x.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <span>
              <span className="font-medium">{rupees(x.amount)}</span>
              {x.note && `, ${x.note}`}
              <span className="block text-ink-soft">
                {rupees(x.instalment)} a month from {x.starts_on.slice(0, 7)}. {rupees(x.outstanding)} left.
              </span>
            </span>
            <span className="flex items-center gap-3">
              <Pill tone={x.status === "active" ? "warn" : "soft"}>{STATUS[x.status]}</Pill>
              {canManage && x.status === "active" && (
                <button type="button" className="underline" onClick={() => cancel.mutate(x.id)}>
                  Stop recovery
                </button>
              )}
            </span>
          </li>
        ))}
      </ul>
      {canManage && (
        <form onSubmit={submit} className="mt-4 grid gap-3 sm:grid-cols-4" noValidate>
          <Field label="Loan amount">
            <input inputMode="decimal" className={inputClass} value={amount} onChange={(e) => setAmount(e.target.value)} />
          </Field>
          <Field label="Monthly instalment">
            <input inputMode="decimal" className={inputClass} value={instalment} onChange={(e) => setInstalment(e.target.value)} />
          </Field>
          <Field label="First deduction in">
            <input type="month" className={inputClass} value={month} onChange={(e) => setMonth(e.target.value)} />
          </Field>
          <Field label="Note (shown on the payslip)">
            <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} />
          </Field>
          <div className="sm:col-span-4">
            <button type="submit" className={buttonClass} disabled={give.isPending}>
              Add loan
            </button>
          </div>
        </form>
      )}
      <FormError message={give.error?.message ?? cancel.error?.message} />
    </Panel>
  );
}
