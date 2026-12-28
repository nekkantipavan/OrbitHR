import { useEffect, useState, type FormEvent } from "react";
import {
  useMe,
  useMyTaxDeclaration,
  useSaveMyTaxDeclaration,
} from "../api/hooks";
import { buttonClass, Field, FormError, inputClass } from "../components/Form";
import { PageHeader } from "../components/ui";
import { rupees } from "../lib/money";

/** The financial year that is running now, named by the year it starts in. */
function currentYear(): number {
  const now = new Date();
  return now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1;
}

/** An employee chooses the old or the new tax regime for the year and declares investments. TDS follows the choice. */
export function MyTax() {
  const { data: me } = useMe();
  const [year, setYear] = useState(currentYear());
  const decl = useMyTaxDeclaration(year);
  const save = useSaveMyTaxDeclaration(year);
  const [regime, setRegime] = useState<"new" | "old">("new");
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    if (decl.data) {
      setRegime(decl.data.regime);
      setAmounts(decl.data.deductions);
      setSaved(false);
    }
  }, [decl.data]);
  if (!me?.person_id)
    return (
      <p className="text-sm text-ink-soft">
        This login is not linked to an employee yet. Ask HR to link it.
      </p>
    );
  const sections = Object.entries(decl.data?.limits ?? {});
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate(
      { regime, deductions: regime === "old" ? amounts : {} },
      { onSuccess: () => setSaved(true) },
    );
  }
  return (
    <div className="max-w-2xl">
      <PageHeader
        title="Tax declaration"
        subtitle="Choose how your income tax is worked out. Payroll deducts tax each month to match."
      />
      <form
        onSubmit={submit}
        className="space-y-4 rounded-panel border border-line bg-surface p-4 text-sm"
        noValidate
      >
        <Field label="Financial year">
          <select
            className={inputClass}
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
          >
            {[currentYear() - 1, currentYear(), currentYear() + 1].map((y) => (
              <option key={y} value={y}>
                {y}-{String(y + 1).slice(2)}
              </option>
            ))}
          </select>
        </Field>
        {decl.isError && (
          <p role="alert">Your declaration could not be loaded.</p>
        )}
        <fieldset className="space-y-2">
          <legend className="font-semibold">Regime</legend>
          <label className="flex items-center gap-2">
            <input
              type="radio"
              name="regime"
              checked={regime === "new"}
              onChange={() => setRegime("new")}
            />
            New regime
          </label>
          <label className="flex items-center gap-2">
            <input
              type="radio"
              name="regime"
              checked={regime === "old"}
              disabled={decl.data ? !decl.data.old_regime_available : false}
              onChange={() => setRegime("old")}
            />
            Old regime, with deductions
          </label>
          {decl.data && !decl.data.old_regime_available && (
            <p className="text-ink-soft">
              The company has not set up the old regime for this year.
            </p>
          )}
        </fieldset>
        {regime === "old" && (
          <div className="space-y-3">
            <p className="text-ink-soft">
              Enter what you expect to invest or pay this year. Each section
              counts only up to its limit.
            </p>
            {sections.map(([section, limit]) => (
              <Field
                key={section}
                label={`${section} (limit ${rupees(limit)})`}
              >
                <input
                  inputMode="decimal"
                  className={inputClass}
                  value={amounts[section] ?? ""}
                  onChange={(e) =>
                    setAmounts({ ...amounts, [section]: e.target.value })
                  }
                />
              </Field>
            ))}
            {decl.data && (
              <p>Counted for tax now: {rupees(decl.data.counted)}</p>
            )}
          </div>
        )}
        <button type="submit" className={buttonClass} disabled={save.isPending}>
          Save declaration
        </button>
        {saved && (
          <p role="status">Saved. Payroll uses this from the next run.</p>
        )}
        <FormError message={save.error?.message} />
      </form>
    </div>
  );
}
