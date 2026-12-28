import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { FormError, inputClass } from "./Form";

export const STAGES = [
  { key: "applied", label: "Applied" },
  { key: "screening", label: "Screening" },
  { key: "interview", label: "Interview" },
  { key: "offer", label: "Offer" },
  { key: "joined", label: "Joined" },
  { key: "rejected", label: "Rejected" },
] as const;

type Candidate = { id: string; name: string; phone: string; email: string; stage: string; note: string; opening: string; opening_title: string };

/** Candidates in columns by stage, with a way to move each one on. */
export function HiringBoard({ canManage }: { canManage: boolean }) {
  const client = useQueryClient();
  const list = useQuery({
    queryKey: ["records", "/candidates"],
    queryFn: async () => {
      const body = await api<Candidate[] | { results: Candidate[] }>("/candidates");
      return Array.isArray(body) ? body : body.results;
    },
  });
  const move = useMutation({
    mutationFn: ({ id, stage }: { id: string; stage: string }) => api(`/candidates/${id}`, { method: "PATCH", body: { stage } }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["records", "/candidates"] }),
  });
  const rows = list.data ?? [];
  return (
    <section aria-label="Hiring pipeline">
      <h2 className="mb-3 text-base font-semibold">Pipeline</h2>
      {list.data && rows.length === 0 && <p className="text-sm text-ink-soft">No candidates yet.</p>}
      <div className="flex gap-3 overflow-x-auto pb-2">
        {STAGES.map((s) => {
          const here = rows.filter((c) => c.stage === s.key);
          return (
            <div key={s.key} className="w-56 shrink-0 rounded-panel border border-line bg-wash/60 p-3" role="group" aria-label={s.label}>
              <p className="mb-2 text-sm font-semibold">
                {s.label} <span className="font-normal text-ink-soft">{here.length}</span>
              </p>
              <ul className="space-y-2">
                {here.map((c) => (
                  <li key={c.id} className="rounded-control border border-line bg-surface p-2 text-sm">
                    <span className="block font-medium">{c.name}</span>
                    <span className="block text-ink-soft">{c.opening_title}</span>
                    {canManage && (
                      <select
                        aria-label={`Move ${c.name}`}
                        className={`${inputClass} mt-2 py-1 text-xs`}
                        value={c.stage}
                        onChange={(e) => move.mutate({ id: c.id, stage: e.target.value })}
                      >
                        {STAGES.map((o) => (
                          <option key={o.key} value={o.key}>{o.label}</option>
                        ))}
                      </select>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </div>
      <FormError message={move.error?.message} />
    </section>
  );
}
