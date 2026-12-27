import { useState, type FormEvent } from "react";
import { useAnnouncements, useMe, usePostAnnouncement, useRemoveAnnouncement } from "../api/hooks";
import { buttonClass, Field, FormError, inputClass } from "../components/Form";
import { PageHeader } from "../components/ui";

/** Notices from HR. Everyone reads; people with the permission post and remove. */
export function Announcements() {
  const { data: me } = useMe();
  const manage = !!me?.permissions.includes("announcements.manage");
  const list = useAnnouncements(manage);
  const post = usePostAnnouncement();
  const remove = useRemoveAnnouncement();
  const [form, setForm] = useState({ title: "", body: "", starts_on: "", ends_on: "" });
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value });
  function submit(e: FormEvent) {
    e.preventDefault();
    post.mutate(form, { onSuccess: () => setForm({ title: "", body: "", starts_on: "", ends_on: "" }) });
  }
  return (
    <div className="max-w-4xl">
      <PageHeader title="Announcements" subtitle="Notices from HR to everyone, or to one plant." />
      <div className="divide-y divide-line [&>section]:py-7 [&>section:first-child]:pt-0">
        {manage && (
          <section>
            <h2 className="text-base font-semibold">Post a notice</h2>
            <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-2" noValidate>
              <div className="sm:col-span-2"><Field label="Title"><input className={inputClass} value={form.title} onChange={set("title")} /></Field></div>
              <div className="sm:col-span-2"><Field label="Message"><textarea rows={3} className={inputClass} value={form.body} onChange={set("body")} /></Field></div>
              <Field label="Show from"><input type="date" className={inputClass} value={form.starts_on} onChange={set("starts_on")} /></Field>
              <Field label="Show until"><input type="date" className={inputClass} value={form.ends_on} onChange={set("ends_on")} /></Field>
              <div className="sm:col-span-2"><button type="submit" className={buttonClass} disabled={!form.title.trim() || !form.body.trim() || post.isPending}>Post notice</button></div>
            </form>
            <FormError message={post.error?.message} />
          </section>
        )}
        <section>
          {list.data?.length === 0 && <p className="text-sm text-ink-soft">No notices right now.</p>}
          <ul className="divide-y divide-line text-sm">
            {(list.data ?? []).map((a) => (
              <li key={a.id} className="flex items-start justify-between gap-3 py-3">
                <span>
                  <span className="font-medium">{a.title}</span>
                  <span className="block whitespace-pre-wrap">{a.body}</span>
                  <span className="text-ink-soft">{a.created_at.slice(0, 10)}{a.ends_on && `, until ${a.ends_on}`}</span>
                </span>
                {manage && <button type="button" className="text-ink-soft underline" onClick={() => remove.mutate(a.id)}>Remove</button>}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
