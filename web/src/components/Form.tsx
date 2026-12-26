import type { ReactNode } from "react";

export const inputClass = "mt-1 w-full rounded-control border border-line-strong bg-surface px-3 py-2 text-sm";
export const buttonClass =
  "rounded-control bg-action px-3 py-2 text-sm font-semibold text-white hover:bg-action-strong disabled:opacity-60";

export function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-panel border border-line bg-surface p-4">
      <h2 className="text-base font-semibold">{title}</h2>
      <div className="mt-3">{children}</div>
    </section>
  );
}

export function Field({ label, error, children }: { label: string; error?: string; children: ReactNode }) {
  return (
    <label className="block text-sm font-medium">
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
