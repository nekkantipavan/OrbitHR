import { useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import {
  useAddRule,
  useDeleteStructure,
  useMe,
  usePayComponents,
  useSalaryStructures,
  useSavePayComponent,
  useSaveStructure,
  useStatutoryRules,
  useUpdateStructure,
  type SalaryStructure,
} from "../api/hooks";
import type { PayComponent, StatutoryRuleRow } from "../api/types";
import {
  buttonClass,
  Field,
  FormError,
  ghostButtonClass,
  inputClass,
  Panel,
} from "../components/Form";
import { PageHeader } from "../components/ui";

const fieldsOf = (error: unknown): Record<string, string> =>
  error instanceof ApiError ? error.fields : {};
const RULE_NAME = {
  pf: "Provident Fund",
  esi: "ESI",
  pt: "Professional Tax",
  ot: "Overtime",
  lwf: "Labour Welfare Fund",
  bonus: "Bonus",
  gratuity: "Gratuity",
  tds: "Income tax (TDS)",
  tds_old: "Income tax, old regime",
} as const;

export function PayrollSettings() {
  const { data: me } = useMe();
  const canManage = me?.permissions.includes("payroll.manage") ?? false;
  const components = usePayComponents();
  const rules = useStatutoryRules();
  if (components.isError)
    return (
      <p role="alert" className="text-sm">
        You do not have permission to view payroll settings.
      </p>
    );
  return (
    <div className="max-w-4xl space-y-5">
      <PageHeader
        title="Payroll settings"
        subtitle="Pay components and dated statutory rules. Each company enters its own figures."
      />
      <ComponentsPanel items={components.data ?? []} canManage={canManage} />
      <StructuresPanel
        components={components.data ?? []}
        canManage={canManage}
      />
      <RulesPanel items={rules.data ?? []} canManage={canManage} />
    </div>
  );
}

type Draft = {
  name: string;
  pf: boolean;
  esi: boolean;
  pt: boolean;
  lines: {
    component: string;
    amount: string;
    percent: string;
    percent_of: string;
  }[];
};
const EMPTY: Draft = {
  name: "",
  pf: true,
  esi: true,
  pt: true,
  lines: [{ component: "", amount: "", percent: "", percent_of: "" }],
};

function StructuresPanel({
  components,
  canManage,
}: {
  components: PayComponent[];
  canManage: boolean;
}) {
  const list = useSalaryStructures(true);
  const [editing, setEditing] = useState<string | "new" | null>(null);
  return (
    <Panel title="Salary structures">
      <p className="mb-3 text-sm text-ink-soft">
        Named pay patterns such as "Operator grade A". When you give someone a
        salary you can start from one. Changing a structure does not change
        salaries already set.
      </p>
      {list.data?.length === 0 && (
        <p className="text-sm text-ink-soft">No structures yet.</p>
      )}
      <ul className="divide-y divide-line text-sm">
        {(list.data ?? []).map((s) => (
          <StructureRow
            key={s.id}
            structure={s}
            components={components}
            canManage={canManage}
            open={editing === s.id}
            onToggle={() => setEditing(editing === s.id ? null : s.id)}
          />
        ))}
      </ul>
      {canManage &&
        (editing === "new" ? (
          <StructureForm
            components={components}
            onDone={() => setEditing(null)}
          />
        ) : (
          <button
            type="button"
            className={`${ghostButtonClass} mt-3`}
            onClick={() => setEditing("new")}
          >
            Add structure
          </button>
        ))}
    </Panel>
  );
}

function StructureRow({
  structure,
  components,
  canManage,
  open,
  onToggle,
}: {
  structure: SalaryStructure;
  components: PayComponent[];
  canManage: boolean;
  open: boolean;
  onToggle: () => void;
}) {
  const remove = useDeleteStructure();
  const total = structure.lines.reduce((t, l) => t + Number(l.amount), 0);
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <span className="font-medium">{structure.name}</span>
        <span className="text-ink-soft">
          {structure.lines
            .map((l) =>
              l.percent
                ? `${l.component.name} ${l.percent}% (${l.amount})`
                : `${l.component.name} ${l.amount}`,
            )
            .join(", ")}
          , total {total.toFixed(2)}
        </span>
        {canManage && (
          <span className="ml-auto flex gap-3">
            <button type="button" className="underline" onClick={onToggle}>
              Edit<span className="sr-only"> {structure.name}</span>
            </button>
            <button
              type="button"
              className="text-danger underline"
              onClick={() => remove.mutate(structure.id)}
            >
              Delete<span className="sr-only"> {structure.name}</span>
            </button>
          </span>
        )}
      </div>
      {open && (
        <StructureForm
          components={components}
          structure={structure}
          onDone={onToggle}
        />
      )}
    </li>
  );
}

function StructureForm({
  components,
  structure,
  onDone,
}: {
  components: PayComponent[];
  structure?: SalaryStructure;
  onDone: () => void;
}) {
  const create = useSaveStructure();
  const update = useUpdateStructure(structure?.id ?? "");
  const save = structure ? update : create;
  const [d, setD] = useState<Draft>(
    structure
      ? {
          name: structure.name,
          pf: structure.pf_applicable,
          esi: structure.esi_applicable,
          pt: structure.pt_applicable,
          lines: structure.lines.map((l) => ({
            component: l.component.id,
            amount: l.percent_of ? "" : l.amount,
            percent: l.percent ?? "",
            percent_of: l.percent_of ?? "",
          })),
        }
      : EMPTY,
  );
  const earnings = components.filter((c) => c.is_active);
  const setLine = (i: number, patch: Partial<Draft["lines"][number]>) =>
    setD({
      ...d,
      lines: d.lines.map((l, k) => (k === i ? { ...l, ...patch } : l)),
    });
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate(
      {
        name: d.name,
        pf_applicable: d.pf,
        esi_applicable: d.esi,
        pt_applicable: d.pt,
        lines: d.lines
          .filter((l) => l.component)
          .map((l) =>
            l.percent_of
              ? {
                  component: l.component,
                  percent: l.percent,
                  percent_of: l.percent_of,
                }
              : { component: l.component, amount: l.amount },
          ),
      },
      { onSuccess: onDone },
    );
  }
  const tag = structure?.name ?? "new structure";
  return (
    <form
      onSubmit={submit}
      className="mt-3 space-y-3 rounded-control border border-line bg-wash/50 p-3"
      noValidate
    >
      <Field label={`Structure name (${tag})`}>
        <input
          className={inputClass}
          value={d.name}
          onChange={(e) => setD({ ...d, name: e.target.value })}
        />
      </Field>
      <div className="flex flex-wrap gap-4 text-sm">
        {(["pf", "esi", "pt"] as const).map((k) => (
          <label key={k} className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={d[k]}
              onChange={(e) => setD({ ...d, [k]: e.target.checked })}
            />
            {k === "pf"
              ? "Provident Fund"
              : k === "esi"
                ? "ESI"
                : "Professional Tax"}{" "}
            applies
          </label>
        ))}
      </div>
      {d.lines.map((l, i) => (
        <div key={i} className="flex flex-wrap items-end gap-3">
          <Field label={`Component ${i + 1} (${tag})`}>
            <select
              className={inputClass}
              value={l.component}
              onChange={(e) => setLine(i, { component: e.target.value })}
            >
              <option value="">Choose</option>
              {earnings.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label={`Amount type ${i + 1} (${tag})`}>
            <select
              className={inputClass}
              value={l.percent_of ? "percent" : "fixed"}
              onChange={(e) =>
                setLine(
                  i,
                  e.target.value === "percent"
                    ? {
                        percent_of:
                          d.lines.find(
                            (x, k) => k !== i && x.component && !x.percent_of,
                          )?.component ?? "",
                        amount: "",
                      }
                    : { percent_of: "", percent: "" },
                )
              }
            >
              <option value="fixed">Fixed amount</option>
              <option value="percent">Percent of another line</option>
            </select>
          </Field>
          {l.percent_of ? (
            <>
              <Field label={`Percent ${i + 1} (${tag})`}>
                <input
                  className={inputClass}
                  inputMode="decimal"
                  value={l.percent}
                  onChange={(e) => setLine(i, { percent: e.target.value })}
                />
              </Field>
              <Field label={`Percent of ${i + 1} (${tag})`}>
                <select
                  className={inputClass}
                  value={l.percent_of}
                  onChange={(e) => setLine(i, { percent_of: e.target.value })}
                >
                  {d.lines
                    .filter((x, k) => k !== i && x.component && !x.percent_of)
                    .map((x) => (
                      <option key={x.component} value={x.component}>
                        {earnings.find((c) => c.id === x.component)?.name}
                      </option>
                    ))}
                </select>
              </Field>
            </>
          ) : (
            <Field label={`Amount ${i + 1} (${tag})`}>
              <input
                className={inputClass}
                inputMode="decimal"
                value={l.amount}
                onChange={(e) => setLine(i, { amount: e.target.value })}
              />
            </Field>
          )}
          {d.lines.length > 1 && (
            <button
              type="button"
              className="text-danger underline"
              onClick={() =>
                setD({ ...d, lines: d.lines.filter((_, k) => k !== i) })
              }
            >
              Remove line {i + 1}
            </button>
          )}
        </div>
      ))}
      <button
        type="button"
        className="underline"
        onClick={() =>
          setD({
            ...d,
            lines: [
              ...d.lines,
              { component: "", amount: "", percent: "", percent_of: "" },
            ],
          })
        }
      >
        Add a line
      </button>
      <FormError message={save.error?.message} />
      <div className="flex gap-3">
        <button type="submit" className={buttonClass} disabled={save.isPending}>
          {structure ? "Save changes" : "Save structure"}
        </button>
        <button type="button" className={ghostButtonClass} onClick={onDone}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function ComponentsPanel({
  items,
  canManage,
}: {
  items: PayComponent[];
  canManage: boolean;
}) {
  return (
    <Panel title="Pay components">
      <p className="mb-3 text-sm text-ink-soft">
        The headings on a payslip. Earnings are reduced for unpaid days unless
        you switch that off. Mark the earnings that count towards the Provident
        Fund and ESI wage.
      </p>
      {items.length === 0 && (
        <p className="text-sm text-ink-soft">No components yet.</p>
      )}
      <ul className="divide-y divide-line text-sm">
        {items.map((c) => (
          <ComponentRow key={c.id} item={c} canManage={canManage} />
        ))}
      </ul>
      {canManage && <AddComponent />}
    </Panel>
  );
}

function ComponentRow({
  item,
  canManage,
}: {
  item: PayComponent;
  canManage: boolean;
}) {
  const save = useSavePayComponent(item.id);
  const notes = [
    item.kind === "earning" ? "Earning" : "Deduction",
    item.pf_wage && "PF wage",
    item.esi_wage && "ESI wage",
    !item.prorate && "Fixed",
  ]
    .filter(Boolean)
    .join(", ");
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2">
      <span className="font-medium">{item.name}</span>
      <span className="text-ink-soft">
        {item.code}, {notes}
      </span>
      {!item.is_active && <span className="text-ink-soft">Not in use</span>}
      {canManage && (
        <button
          type="button"
          className="ml-auto text-action underline"
          disabled={save.isPending}
          onClick={() => save.mutate({ is_active: !item.is_active })}
        >
          {item.is_active
            ? `Stop using ${item.code}`
            : `Use ${item.code} again`}
        </button>
      )}
    </li>
  );
}

function AddComponent() {
  const save = useSavePayComponent();
  const blank = {
    code: "",
    name: "",
    kind: "earning",
    pf_wage: false,
    esi_wage: false,
    prorate: true,
  };
  const [form, setForm] = useState(blank);
  const errors = fieldsOf(save.error);
  const earning = form.kind === "earning";
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate(
      {
        ...form,
        pf_wage: earning && form.pf_wage,
        esi_wage: earning && form.esi_wage,
      },
      { onSuccess: () => setForm(blank) },
    );
  }
  return (
    <form
      onSubmit={submit}
      className="mt-4 grid gap-3 sm:grid-cols-3"
      noValidate
    >
      <Field label="Component code" error={errors.code}>
        <input
          className={inputClass}
          value={form.code}
          onChange={(e) => setForm({ ...form, code: e.target.value })}
        />
      </Field>
      <Field label="Component name" error={errors.name}>
        <input
          className={inputClass}
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
      </Field>
      <Field label="Kind" error={errors.kind}>
        <select
          className={inputClass}
          value={form.kind}
          onChange={(e) => setForm({ ...form, kind: e.target.value })}
        >
          <option value="earning">Earning</option>
          <option value="deduction">Deduction</option>
        </select>
      </Field>
      <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm sm:col-span-3">
        {earning && (
          <>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={form.pf_wage}
                onChange={(e) =>
                  setForm({ ...form, pf_wage: e.target.checked })
                }
              />
              Counts towards PF wage
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={form.esi_wage}
                onChange={(e) =>
                  setForm({ ...form, esi_wage: e.target.checked })
                }
              />
              Counts towards ESI wage
            </label>
          </>
        )}
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={form.prorate}
            onChange={(e) => setForm({ ...form, prorate: e.target.checked })}
          />
          Reduced for unpaid days
        </label>
      </div>
      <div className="sm:col-span-3">
        <button type="submit" className={buttonClass} disabled={save.isPending}>
          Add component
        </button>
        <FormError
          message={
            save.error?.message && !Object.keys(errors).length
              ? save.error.message
              : undefined
          }
        />
      </div>
    </form>
  );
}

const summary = (r: StatutoryRuleRow): string => {
  if (r.kind === "pt" || r.kind === "tds" || r.kind === "tds_old")
    return `${(r.rules.slabs as unknown[]).length} slabs`;
  return Object.entries(r.rules)
    .map(([k, v]) => `${k.replace(/_/g, " ")} ${v}`)
    .join(", ");
};

/** One slab per line: "from, to, amount"; leave `to` empty for the top slab. */
export function parseSlabs(
  text: string,
): { from: number; to: number | null; amount: number }[] {
  return text
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean)
    .map((line) => {
      const [from, to, amount] = line.split(",").map((x) => x.trim());
      return {
        from: Number(from),
        to: to === "" || to === undefined ? null : Number(to),
        amount: Number(amount),
      };
    });
}

function RulesPanel({
  items,
  canManage,
}: {
  items: StatutoryRuleRow[];
  canManage: boolean;
}) {
  return (
    <Panel title="Statutory rules">
      <p className="mb-3 text-sm text-ink-soft">
        Rates and slabs are kept as dated versions, so a change from a given
        month never alters months already paid. Each company enters the figures
        that apply to it. Check them against the current government
        notifications.
      </p>
      {items.length === 0 && (
        <p className="text-sm text-ink-soft">No rules entered yet.</p>
      )}
      <ul className="divide-y divide-line text-sm">
        {items.map((r) => (
          <li key={r.id} className="py-2">
            <span className="font-medium">
              {RULE_NAME[r.kind]}
              {r.state ? `, ${r.state}` : ""}
            </span>{" "}
            <span className="text-ink-soft">
              from {r.effective_from}: {summary(r)}
            </span>
          </li>
        ))}
      </ul>
      {canManage && <AddRule />}
    </Panel>
  );
}

const PF_FIELDS = [
  ["wage_ceiling", "Wage ceiling"],
  ["employee_rate", "Employee rate (%)"],
  ["employer_rate", "Employer rate (%)"],
  ["eps_rate", "Pension share rate (%)"],
  ["eps_wage_ceiling", "Pension wage ceiling (optional)"],
  ["edli_wage_ceiling", "EDLI wage ceiling (optional)"],
] as const;
// left out of the rule when empty, so the server uses the main wage ceiling
const OPTIONAL = new Set(["eps_wage_ceiling", "edli_wage_ceiling"]);
const byState = (kind: string) => kind === "pt" || kind === "lwf";
const ESI_FIELDS = [
  ["wage_threshold", "Wage threshold"],
  ["employee_rate", "Employee rate (%)"],
  ["employer_rate", "Employer rate (%)"],
] as const;

const LWF_FIELDS = [
  ["employee_amount", "Employee amount"],
  ["employer_amount", "Employer amount"],
  ["wage_ceiling", "Only up to gross pay of (optional)"],
] as const;

const BONUS_FIELDS = [
  ["rate", "Bonus rate (%)"],
  ["eligibility_wage", "Eligible up to monthly wage of"],
  ["calculation_ceiling", "Worked out on at most (a month)"],
  ["min_days", "Days worked to qualify"],
] as const;
const GRATUITY_FIELDS = [
  ["days_per_year", "Days of wage per year of service"],
  ["month_days", "Working days in a month"],
  ["min_years", "Years of service to qualify"],
  ["cap", "Most that is paid"],
] as const;

const TDS_FIELDS = [
  ["standard_deduction", "Standard deduction (a year)"],
  ["rebate_limit", "No tax up to taxable income of"],
  ["cess_rate", "Cess (%)"],
] as const;

const OT_FIELDS = [
  ["multiplier", "Pay multiple (2 means double)"],
  ["days_divisor", "Days a month for the hourly wage"],
  ["hours_per_day", "Hours in a day"],
] as const;

function AddRule() {
  const add = useAddRule();
  const [kind, setKind] = useState<keyof typeof RULE_NAME>("pf");
  const [months, setMonths] = useState("");
  const [state, setState] = useState("");
  const [from, setFrom] = useState("");
  const [nums, setNums] = useState<Record<string, string>>({});
  const [slabs, setSlabs] = useState("");
  const [surcharge, setSurcharge] = useState("");
  const [limits, setLimits] = useState("");
  const fields =
    kind === "pf"
      ? PF_FIELDS
      : kind === "esi"
        ? ESI_FIELDS
        : kind === "ot"
          ? OT_FIELDS
          : kind === "lwf"
            ? LWF_FIELDS
            : kind === "bonus"
              ? BONUS_FIELDS
              : kind === "gratuity"
                ? GRATUITY_FIELDS
                : kind === "tds" || kind === "tds_old"
                  ? TDS_FIELDS
                  : [];
  function submit(e: FormEvent) {
    e.preventDefault();
    // the Labour Welfare Fund's wage limit is optional too (the other rules' wage ceilings are not)
    const optional = (k: string) =>
      OPTIONAL.has(k) || (kind === "lwf" && k === "wage_ceiling");
    const numbers = Object.fromEntries(
      fields
        .filter(([k]) => !optional(k) || nums[k]?.trim())
        .map(([k]) => [k, nums[k] ?? ""]),
    );
    const rules =
      kind === "pt"
        ? { slabs: parseSlabs(slabs) }
        : kind === "lwf"
          ? {
              ...numbers,
              months: months
                .split(",")
                .map((m) => Number(m.trim()))
                .filter(Boolean),
            }
          : kind === "tds" || kind === "tds_old"
            ? {
                ...numbers,
                ...(kind === "tds_old"
                  ? {
                      deduction_limits: Object.fromEntries(
                        limits
                          .trim()
                          .split("\n")
                          .map((line) => line.split(",").map((x) => x.trim()))
                          .filter(([section]) => section)
                          .map(([section, limit]) => [section, limit ?? ""]),
                      ),
                    }
                  : {}),
                slabs: parseSlabs(slabs).map(({ amount, ...slab }) => ({
                  ...slab,
                  rate: amount,
                })),
                ...(surcharge.trim()
                  ? {
                      surcharge: surcharge
                        .trim()
                        .split("\n")
                        .map((line) => line.split(","))
                        .map(([above, rate]) => ({
                          above: above?.trim() ?? "",
                          rate: rate?.trim() ?? "",
                        })),
                    }
                  : {}),
              }
            : numbers;
    add.mutate(
      { kind, state: byState(kind) ? state : "", effective_from: from, rules },
      {
        onSuccess: () => {
          setNums({});
          setSlabs("");
          setSurcharge("");
          setLimits("");
        },
      },
    );
  }
  return (
    <form
      onSubmit={submit}
      className="mt-4 grid gap-3 sm:grid-cols-4"
      noValidate
    >
      <Field label="Rule">
        <select
          className={inputClass}
          value={kind}
          onChange={(e) => setKind(e.target.value as keyof typeof RULE_NAME)}
        >
          <option value="pf">Provident Fund</option>
          <option value="esi">ESI</option>
          <option value="pt">Professional Tax</option>
          <option value="ot">Overtime</option>
          <option value="lwf">Labour Welfare Fund</option>
          <option value="bonus">Bonus</option>
          <option value="gratuity">Gratuity</option>
          <option value="tds">Income tax (TDS)</option>
          <option value="tds_old">Income tax, old regime</option>
        </select>
      </Field>
      <Field label="Effective from (first of a month)">
        <input
          type="date"
          className={inputClass}
          value={from}
          onChange={(e) => setFrom(e.target.value)}
        />
      </Field>
      {kind === "lwf" && (
        <Field label="Months taken (numbers, for example 6, 12)">
          <input
            className={inputClass}
            value={months}
            onChange={(e) => setMonths(e.target.value)}
          />
        </Field>
      )}
      {byState(kind) && (
        <Field label="State">
          <input
            className={inputClass}
            value={state}
            onChange={(e) => setState(e.target.value)}
          />
        </Field>
      )}
      {fields.map(([key, label]) => (
        <Field key={key} label={label}>
          <input
            inputMode="decimal"
            className={inputClass}
            value={nums[key] ?? ""}
            onChange={(e) => setNums({ ...nums, [key]: e.target.value })}
          />
        </Field>
      ))}
      {(kind === "pt" || kind === "tds" || kind === "tds_old") && (
        <div className="sm:col-span-4">
          <Field
            label={`Slabs, one per line as: from, to, ${kind === "pt" ? "amount" : "rate %"} (leave to empty for the top slab)`}
          >
            <textarea
              className={inputClass}
              rows={4}
              value={slabs}
              onChange={(e) => setSlabs(e.target.value)}
              placeholder={"0, 15000, 0\n15000, , 200"}
            />
          </Field>
        </div>
      )}
      {kind === "tds_old" && (
        <div className="sm:col-span-4">
          <Field label="Deduction limits, one per line as: section, limit (for example 80C, 150000)">
            <textarea
              className={inputClass}
              rows={3}
              value={limits}
              onChange={(e) => setLimits(e.target.value)}
              placeholder={"80C, 150000\n80D, 25000"}
            />
          </Field>
        </div>
      )}
      {(kind === "tds" || kind === "tds_old") && (
        <div className="sm:col-span-4">
          <Field label="Surcharge, one per line as: income above, rate % (optional)">
            <textarea
              className={inputClass}
              rows={3}
              value={surcharge}
              onChange={(e) => setSurcharge(e.target.value)}
            />
          </Field>
        </div>
      )}
      <div className="sm:col-span-4">
        <button type="submit" className={buttonClass} disabled={add.isPending}>
          Add rule version
        </button>
        <FormError message={add.error?.message} />
      </div>
    </form>
  );
}
