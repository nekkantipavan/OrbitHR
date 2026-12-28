import { FileText, IdCard } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import {
  useAskDocument,
  useDocumentRequests,
  useHandleDocumentRequest,
  useMyDocumentRequests,
  type DocumentRequestRow,
} from "../api/hooks";
import {
  buttonClass,
  Field,
  FormError,
  ghostButtonClass,
  inputClass,
  Panel,
} from "../components/Form";
import {
  EmptyState,
  PageHeader,
  Pill,
  SearchBox,
  StatCard,
  Tabs,
} from "../components/ui";

export const KINDS: Record<string, string> = {
  employment_certificate: "Employment certificate",
  salary_certificate: "Salary certificate",
  experience_letter: "Experience letter",
  address_proof: "Address proof letter",
  id_card_new: "New ID card",
  id_card_reissue: "Replacement ID card (lost or damaged)",
  other: "Other",
};
const TONE = { requested: "warn", ready: "good", declined: "soft" } as const;
const WORD = {
  requested: "Requested",
  ready: "Ready",
  declined: "Declined",
} as const;

/** What staff see: ask for a letter and follow the answer. */
export function MyDocuments() {
  const mine = useMyDocumentRequests();
  const ask = useAskDocument();
  const [kind, setKind] = useState("employment_certificate");
  const [note, setNote] = useState("");
  function submit(e: FormEvent) {
    e.preventDefault();
    ask.mutate({ kind, note }, { onSuccess: () => setNote("") });
  }
  return (
    <div className="max-w-3xl space-y-5">
      <PageHeader
        title="Documents"
        subtitle="Ask HR for a letter or certificate. You will see the answer here and in My updates."
      />
      <Panel title="New request">
        <form
          onSubmit={submit}
          className="grid gap-3 sm:grid-cols-2"
          noValidate
        >
          <Field label="Which document">
            <select
              className={inputClass}
              value={kind}
              onChange={(e) => setKind(e.target.value)}
            >
              {Object.entries(KINDS).map(([k, l]) => (
                <option key={k} value={k}>
                  {l}
                </option>
              ))}
            </select>
          </Field>
          <Field label="What is it for (optional)">
            <input
              className={inputClass}
              value={note}
              maxLength={500}
              onChange={(e) => setNote(e.target.value)}
            />
          </Field>
          <FormError message={ask.error?.message} />
          <div className="sm:col-span-2">
            <button
              type="submit"
              className={buttonClass}
              disabled={ask.isPending}
            >
              Send request
            </button>
          </div>
        </form>
      </Panel>
      <Panel title="My requests">
        {mine.data?.length === 0 && (
          <EmptyState
            icon={FileText}
            title="No requests yet"
            text="Ask for a certificate or letter above."
          />
        )}
        <ul className="divide-y divide-line text-sm">
          {(mine.data ?? []).map((r) => (
            <li
              key={r.id}
              className="flex flex-wrap items-center justify-between gap-2 py-3"
            >
              <span>
                <span className="font-medium">{r.kind_label}</span>
                <span className="block text-ink-soft">
                  {r.response || r.note}
                </span>
              </span>
              <Pill tone={TONE[r.status]}>{WORD[r.status]}</Pill>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}

/** What HR sees: every request from the plants this login covers, with Ready and Decline. */
export function DocumentQueue() {
  const rows = useDocumentRequests(true);
  const [tab, setTab] = useState<"requested" | "ready" | "declined" | "all">(
    "requested",
  );
  const [find, setFind] = useState("");
  const [type, setType] = useState<"letters" | "cards">("letters");
  const everything = rows.data ?? [];
  const isCard = (kind: string) => kind.startsWith("id_card");
  const cardsWaiting = everything.filter(
    (r) => isCard(r.kind) && r.status === "requested",
  ).length;
  const all = everything.filter((r) => isCard(r.kind) === (type === "cards"));
  const count = (s: string) => all.filter((r) => r.status === s).length;
  const needle = find.trim().toLowerCase();
  const shown = all.filter(
    (r) =>
      (tab === "all" || r.status === tab) &&
      (!needle ||
        `${r.person.employee_code} ${r.person.name} ${r.kind_label}`
          .toLowerCase()
          .includes(needle)),
  );
  return (
    <div className="max-w-5xl space-y-5">
      <PageHeader
        title="Document requests"
        subtitle="Letters and certificates staff have asked for."
      />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          index={1}
          icon={FileText}
          title="Waiting"
          value={count("requested")}
          tint="sand"
          footer="Need an answer"
        />
        <StatCard
          index={2}
          icon={FileText}
          title="Ready"
          value={count("ready")}
          tint="mint"
          footer="Staff can collect"
        />
        <StatCard
          index={3}
          icon={FileText}
          title="Declined"
          value={count("declined")}
          tint="rose"
          footer="With a reason"
        />
        <StatCard
          index={4}
          icon={IdCard}
          title="ID cards to print"
          value={cardsWaiting}
          tint="lilac"
          footer="New and replacement"
        />
      </div>
      <Panel title="Requests">
        <Tabs
          tabs={[
            { key: "letters", label: "Letters" },
            { key: "cards", label: "ID cards", count: cardsWaiting },
          ]}
          active={type}
          onChange={setType}
        />
        <div className="mt-3" />
        <Tabs
          tabs={[
            { key: "requested", label: "Waiting", count: count("requested") },
            { key: "ready", label: "Ready", count: count("ready") },
            { key: "declined", label: "Declined", count: count("declined") },
            { key: "all", label: "All", count: all.length },
          ]}
          active={tab}
          onChange={setTab}
        />
        <div className="my-3 max-w-sm">
          <SearchBox
            value={find}
            onChange={setFind}
            placeholder="Search staff or document"
            label="Search requests"
          />
        </div>
        <FormError message={rows.error?.message} />
        {rows.data && shown.length === 0 && (
          <p className="text-sm text-ink-soft">Nothing here.</p>
        )}
        <ul className="divide-y divide-line text-sm">
          {shown.map((r) => (
            <Row key={r.id} row={r} />
          ))}
        </ul>
      </Panel>
    </div>
  );
}

/** HR picks a letter template and downloads the letter filled in for the person who asked. */
function LetterLink({ row }: { row: DocumentRequestRow }) {
  const templates = useQuery({
    queryKey: ["letter-templates"],
    retry: false,
    queryFn: () => api<{ id: string; name: string }[]>("/letter-templates"),
  });
  const [chosen, setChosen] = useState("");
  const list = templates.data ?? [];
  if (list.length === 0) return null;
  const id = chosen || list[0].id;
  return (
    <div className="flex items-end gap-2">
      <label className="text-sm font-medium">
        Letter for {row.person.name}
        <select
          className={`${inputClass} mt-1`}
          value={id}
          onChange={(e) => setChosen(e.target.value)}
        >
          {list.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </select>
      </label>
      <a
        className={ghostButtonClass}
        href={`/api/v1/people/${row.person.id}/letters/${id}.pdf`}
      >
        Download letter
      </a>
    </div>
  );
}

function Row({ row }: { row: DocumentRequestRow }) {
  const handle = useHandleDocumentRequest();
  const [text, setText] = useState("");
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>
          <span className="font-medium">
            {row.person.employee_code} {row.person.name}
          </span>
          <span className="block text-ink-soft">
            {row.kind_label}
            {row.note && `: ${row.note}`}
          </span>
        </span>
        <Pill tone={TONE[row.status]}>{WORD[row.status]}</Pill>
      </div>
      {row.status === "requested" ? (
        <div className="mt-2 flex flex-wrap items-end gap-3">
          {!row.kind.startsWith("id_card") && <LetterLink row={row} />}
          <label className="text-sm font-medium">
            Reply to {row.person.name}
            <input
              className={`${inputClass} mt-1`}
              value={text}
              maxLength={500}
              onChange={(e) => setText(e.target.value)}
              placeholder={
                row.kind.startsWith("id_card")
                  ? "Collect from the gate office"
                  : "Collect from the HR desk"
              }
            />
          </label>
          <button
            type="button"
            className={buttonClass}
            disabled={handle.isPending}
            onClick={() =>
              handle.mutate({ id: row.id, status: "ready", response: text })
            }
          >
            {row.kind.startsWith("id_card") ? "Mark printed" : "Mark ready"}
            <span className="sr-only"> for {row.person.name}</span>
          </button>
          <button
            type="button"
            className={ghostButtonClass}
            disabled={handle.isPending || !text.trim()}
            onClick={() =>
              handle.mutate({ id: row.id, status: "declined", response: text })
            }
          >
            Decline<span className="sr-only"> for {row.person.name}</span>
          </button>
          <FormError message={handle.error?.message} />
        </div>
      ) : (
        row.response && <p className="mt-1 text-ink-soft">{row.response}</p>
      )}
    </li>
  );
}
