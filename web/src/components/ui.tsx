import { ChevronLeft, ChevronRight, RefreshCw, Search, type LucideIcon } from "lucide-react";
import { useState, type ReactNode, type SelectHTMLAttributes } from "react";
import { NavLink } from "react-router-dom";
import { STATUS_CLASS, STATUS_LABEL } from "../lib/attendance";
import { ghostButtonClass, pillInputClass } from "./Form";

/** Title with an optional count badge, a one-line description, and actions on the right. */
export function PageHeader({
  title,
  count,
  subtitle,
  actions,
  onRefresh,
}: {
  title: string;
  count?: number;
  subtitle?: string;
  actions?: ReactNode;
  onRefresh?: () => void;
}) {
  return (
    <header className="mb-5 flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          {count !== undefined && (
            <span title={`${count} in total`} className="rounded-full bg-wash px-2.5 py-0.5 text-xs font-semibold text-ink-soft">
              {count}
            </span>
          )}
        </div>
        {subtitle && <p className="mt-1 max-w-2xl text-sm text-ink-soft">{subtitle}</p>}
      </div>
      <div className="flex items-center gap-2">
        {actions}
        {onRefresh && (
          <button type="button" aria-label="Refresh" onClick={onRefresh} className="grid size-10 place-items-center rounded-full border border-line-strong hover:bg-wash">
            <RefreshCw size={16} aria-hidden />
          </button>
        )}
      </div>
    </header>
  );
}

const TINTS = {
  blue: "bg-tint-blue",
  sand: "bg-tint-sand",
  mint: "bg-tint-mint",
  lilac: "bg-tint-lilac",
  rose: "bg-tint-rose",
} as const;

/** A summary card: numbered, with an icon chip, a tag, a big figure and a line of detail. */
export function StatCard({
  index,
  icon: Icon,
  title,
  hint,
  value,
  unit,
  tag,
  footer,
  tint = "blue",
  tone = "good",
}: {
  index?: number;
  icon: LucideIcon;
  title: string;
  hint?: string;
  value: ReactNode;
  unit?: string;
  tag?: string;
  footer?: ReactNode;
  tint?: keyof typeof TINTS;
  tone?: "good" | "bad" | "neutral";
}) {
  return (
    <section aria-label={title} className={`rounded-panel p-5 ${TINTS[tint]}`}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-semibold text-ink-soft">
          {index !== undefined && <span className="tabular-nums">{String(index).padStart(2, "0")}</span>}
          <span className="grid size-7 place-items-center rounded-full bg-surface text-ink">
            <Icon size={14} aria-hidden />
          </span>
        </div>
        {tag && <span className="rounded-full bg-surface px-2.5 py-0.5 text-xs font-medium">{tag}</span>}
      </div>
      <h3 className="mt-3 text-sm font-semibold">{title}</h3>
      {hint && <p className="text-xs text-ink-soft">{hint}</p>}
      <p className={`mt-3 text-3xl font-semibold tabular-nums ${tone === "bad" ? "text-danger" : tone === "neutral" ? "text-ink" : "text-good"}`}>
        {value}
        {unit && <span className="ml-1 text-sm font-medium text-ink-soft">{unit}</span>}
      </p>
      {footer && <div className="mt-1 text-sm text-ink-soft">{footer}</div>}
    </section>
  );
}

const PILL = {
  good: "bg-good text-white",
  warn: "bg-warn text-white",
  danger: "bg-danger text-white",
  soft: "bg-wash text-ink",
} as const;
export function Pill({ tone = "soft", children }: { tone?: keyof typeof PILL; children: ReactNode }) {
  return <span className={`inline-block whitespace-nowrap rounded-full px-3 py-0.5 text-xs font-semibold ${PILL[tone]}`}>{children}</span>;
}

export function Avatar({ name, size = "md", photoOf }: { name: string; size?: "sm" | "md" | "lg"; photoOf?: string }) {
  const [broken, setBroken] = useState(false);
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("");
  const box = size === "lg" ? "size-20 text-2xl" : size === "sm" ? "size-7 text-[10px]" : "size-9 text-xs";
  if (photoOf && !broken)
    return <img src={`/api/v1/people/${photoOf}/photo`} alt="" onError={() => setBroken(true)} className={`shrink-0 rounded-full object-cover ${box}`} />;
  return (
    <span aria-hidden className={`grid shrink-0 place-items-center rounded-full bg-wash font-semibold text-ink-soft ${box}`}>
      {initials}
    </span>
  );
}

export function SearchBox({
  value,
  onChange,
  placeholder,
  label,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
  label: string;
}) {
  return (
    <div className="relative w-full max-w-sm">
      <Search size={16} aria-hidden className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-ink-soft" />
      <input
        aria-label={label}
        className={`${pillInputClass} w-full pl-10`}
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}

export function EmptyState({ icon: Icon, title, text }: { icon: LucideIcon; title: string; text?: string }) {
  return (
    <div className="grid place-items-center gap-1 py-10 text-center">
      <span className="mb-2 grid size-14 place-items-center rounded-2xl bg-wash text-ink-soft">
        <Icon size={22} aria-hidden />
      </span>
      <p className="font-semibold">{title}</p>
      {text && <p className="max-w-xs text-sm text-ink-soft">{text}</p>}
    </div>
  );
}

/** Tabs that are real links, so each tab has its own address and the back button works. */
export function TabLinks({ tabs }: { tabs: { to: string; label: string; end?: boolean }[] }) {
  return (
    <nav aria-label="Sections" className="mb-5 flex gap-1 overflow-x-auto border-b border-line">
      {tabs.map((t) => (
        <NavLink
          key={t.to}
          to={t.to}
          end={t.end}
          className={({ isActive }) =>
            `-mb-px whitespace-nowrap border-b-2 px-4 py-3 text-sm font-medium ${
              isActive ? "border-ink text-ink" : "border-transparent text-ink-soft hover:text-ink"
            }`
          }
        >
          {t.label}
        </NavLink>
      ))}
    </nav>
  );
}

/** Tabs that switch content on the same page. */
export function Tabs<T extends string>({
  tabs,
  active,
  onChange,
}: {
  tabs: { key: T; label: string; count?: number }[];
  active: T;
  onChange: (key: T) => void;
}) {
  return (
    <div role="tablist" className="mb-5 flex gap-1 overflow-x-auto border-b border-line">
      {tabs.map((t) => (
        <button
          key={t.key}
          type="button"
          role="tab"
          aria-selected={active === t.key}
          onClick={() => onChange(t.key)}
          className={`-mb-px flex items-center gap-2 whitespace-nowrap border-b-2 px-4 py-3 text-sm font-medium ${
            active === t.key ? "border-ink text-ink" : "border-transparent text-ink-soft hover:text-ink"
          }`}
        >
          {t.label}
          {t.count !== undefined && <span className="rounded-full bg-wash px-2 py-0.5 text-xs">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

/** "50 / page", "Showing 1-50 of 125", and numbered pages. */
export function Pagination({
  page,
  pageSize,
  total,
  onPage,
  onPageSize,
  sizes = [25, 50, 100],
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (p: number) => void;
  onPageSize?: (n: number) => void;
  sizes?: number[];
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  const numbers = Array.from({ length: pages }, (_, i) => i + 1).filter((n) => n === 1 || n === pages || Math.abs(n - page) <= 1);
  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm">
      {onPageSize ? (
        <select aria-label="Rows per page" className={pillInputClass} value={pageSize} onChange={(e) => onPageSize(Number(e.target.value))}>
          {sizes.map((n) => (
            <option key={n} value={n}>
              {n} / page
            </option>
          ))}
        </select>
      ) : (
        <span />
      )}
      <div className="flex items-center gap-2">
        <span className="mr-2 text-ink-soft">
          Showing {from}-{to} of {total}
        </span>
        <button type="button" aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)} className="grid size-9 place-items-center rounded-xl border border-line disabled:opacity-40">
          <ChevronLeft size={16} aria-hidden />
        </button>
        {numbers.map((n, i) => (
          <span key={n} className="flex items-center gap-2">
            {i > 0 && n - numbers[i - 1] > 1 && <span className="text-ink-soft">…</span>}
            <button
              type="button"
              aria-label={`Page ${n}`}
              aria-current={n === page ? "page" : undefined}
              onClick={() => onPage(n)}
              className={`grid size-9 place-items-center rounded-xl text-sm font-semibold ${n === page ? "bg-ink text-white" : "hover:bg-wash"}`}
            >
              {n}
            </button>
          </span>
        ))}
        <button type="button" aria-label="Next page" disabled={page >= pages} onClick={() => onPage(page + 1)} className="grid size-9 place-items-center rounded-xl border border-line disabled:opacity-40">
          <ChevronRight size={16} aria-hidden />
        </button>
      </div>
    </div>
  );
}

export { ghostButtonClass };

/** Column heads for tables: small, grey, capitalised on a quiet band. */
export const thClass = "px-4 py-3 text-xs font-semibold uppercase tracking-wide text-ink-soft";
export const tdClass = "px-4 py-3";

/** A pill-shaped dropdown for filters and pickers in a toolbar (the arrow comes from the global select style). */
export function Select({ className = "", children, ...rest }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select {...rest} className={`${pillInputClass} min-w-40 cursor-pointer ${className}`}>
      {children}
    </select>
  );
}

/** An attendance status as a pill. Colour never carries the meaning alone: the label is always shown. */
export function StatusPill({ status, small = false }: { status: string; small?: boolean }) {
  return (
    <span
      className={`inline-flex rounded-full font-semibold ${small ? "px-2 py-0.5 text-[11px]" : "px-3 py-0.5 text-xs"} ${STATUS_CLASS[status] ?? ""}`}
    >
      {STATUS_LABEL[status] ?? status}
    </span>
  );
}
