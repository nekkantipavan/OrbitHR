import type { ReactNode } from "react";

export const inputClass =
  "mt-1.5 w-full rounded-control border border-line-strong bg-surface px-4 py-2.5 text-sm placeholder:text-ink-soft/70 focus:border-ink";
/** Search boxes, filters and dropdowns in a toolbar are pills, as in the reference. */
export const pillInputClass =
  "rounded-full border border-line-strong bg-surface px-4 py-2.5 text-sm placeholder:text-ink-soft/70 focus:border-ink";
export const buttonClass =
  "inline-flex items-center justify-center gap-2 rounded-full bg-action px-5 py-2.5 text-sm font-semibold text-white hover:bg-action-strong disabled:opacity-60";
export const ghostButtonClass =
  "inline-flex items-center justify-center gap-2 rounded-full border border-line-strong bg-surface px-4 py-2.5 text-sm font-medium hover:bg-wash disabled:opacity-60";

export function Panel({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="rounded-panel border border-line bg-surface p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-semibold">{title}</h2>
        {action}
      </div>
      <div className="mt-3">{children}</div>
    </section>
  );
}

export function Field({ label, error, children }: { label: string; error?: string; children: ReactNode }) {
  return (
    <label className="block text-sm font-medium [&>select]:mt-1 [&>select]:block">
      {label}
      {children}
      {error && <span className="mt-1 block text-xs font-normal text-danger">{error}</span>}
    </label>
  );
}

export function FormError({ message }: { message?: string }) {
  return message ? (
    <p role="alert" className="mt-2 text-sm text-danger">
      {message}
    </p>
  ) : null;
}
