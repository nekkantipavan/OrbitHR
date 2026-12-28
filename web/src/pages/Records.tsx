import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import { useMe } from "../api/hooks";
import { Field, Panel } from "../components/Form";
import { HiringBoard } from "../components/HiringBoard";
import { RecordSection, type FieldSpec, type Row } from "../components/RecordPage";
import { PageHeader, Select } from "../components/ui";

const s = (row: Row, key: string) => String(row[key] ?? "");
const plant: FieldSpec = { key: "plant", label: "Plant", from: { path: "/plants", label: (r) => s(r, "name") } };
// the first 50 by employee code; a search box comes with the people picker
const person: FieldSpec = { key: "person", label: "Employee", from: { path: "/people", label: (r) => `${s(r, "employee_code")} ${s(r, "full_name")}` } };

function useCan() {
  const { data: me } = useMe();
  return (p: string) => me?.permissions.includes(p) ?? false;
}

export function Hiring() {
  const can = useCan();
  return (
    <div className="max-w-5xl space-y-5">
      <PageHeader title="Hiring" subtitle="Openings and the people applying for them." />
      <HiringBoard canManage={can("hiring.manage")} />
      <RecordSection
        title="Openings"
        path="/openings"
        canManage={can("hiring.manage")}
        fields={[plant, { key: "title", label: "Job title" }, { key: "positions", label: "Positions", type: "number" }]}
        line={(r) => `${s(r, "title")}, ${s(r, "positions")} to fill`}
        change={{ key: "status", label: "Status", options: ["open", "closed"] }}
      />
      <RecordSection
        title="Candidates"
        path="/candidates"
        canManage={can("hiring.manage")}
        fields={[
          { key: "opening", label: "Opening", from: { path: "/openings", label: (r) => s(r, "title") } },
          { key: "name", label: "Name" },
          { key: "phone", label: "Phone" },
          { key: "email", label: "Email" },
          { key: "note", label: "Note" },
        ]}
        line={(r) => `${s(r, "name")}, ${s(r, "opening_title")}`}
        change={{ key: "stage", label: "Stage", options: ["applied", "screening", "interview", "offer", "joined", "rejected"] }}
      />
    </div>
  );
}

export function Training() {
  const can = useCan();
  return (
    <div className="max-w-5xl space-y-5">
      <PageHeader title="Training" subtitle="Sessions held and who attended." />
      <RecordSection
        title="Sessions"
        path="/training-sessions"
        canManage={can("training.manage")}
        fields={[{ key: "title", label: "Title" }, { key: "held_on", label: "Held on", type: "date" }, { key: "hours", label: "Hours", type: "number" }, { key: "trainer", label: "Trainer" }, plant]}
        line={(r) => `${s(r, "held_on")}: ${s(r, "title")}, ${s(r, "hours")} hours`}
      />
      <RecordSection
        title="Attendance list"
        path="/training-attendance"
        canManage={can("training.manage")}
        fields={[
          { key: "session", label: "Session", from: { path: "/training-sessions", label: (r) => `${s(r, "held_on")} ${s(r, "title")}` } },
          person,
          { key: "completed", label: "Completed", type: "checkbox" },
        ]}
        line={(r) => `${s(r, "who")}: ${s(r, "session_title")}${r.completed ? ", completed" : ""}`}
        attachment={{ name: "certificate", label: "Certificate", has: "has_certificate" }}
      />
    </div>
  );
}

export function Appraisal() {
  const can = useCan();
  return (
    <div className="max-w-5xl space-y-5">
      <PageHeader title="Appraisal" subtitle="Review cycles and ratings from 1 to 5. A final review cannot be changed." />
      <RecordSection
        title="Cycles"
        path="/appraisal-cycles"
        canManage={can("appraisal.manage")}
        fields={[{ key: "name", label: "Name" }, { key: "starts_on", label: "Starts", type: "date" }, { key: "ends_on", label: "Ends", type: "date" }]}
        line={(r) => `${s(r, "name")}: ${s(r, "starts_on")} to ${s(r, "ends_on")}`}
      />
      <RecordSection
        title="Reviews"
        path="/appraisal-reviews"
        canManage={can("appraisal.manage")}
        fields={[
          { key: "cycle", label: "Cycle", from: { path: "/appraisal-cycles", label: (r) => s(r, "name") } },
          person,
          { key: "rating", label: "Rating (1 to 5)", type: "number" },
          { key: "comments", label: "Comments", type: "textarea" },
        ]}
        line={(r) => `${s(r, "who")}, ${s(r, "cycle_name")}: ${s(r, "rating")} of 5${r.self_rating ? `, self-rating ${s(r, "self_rating")}` : ""}`}
        change={{ key: "status", label: "Status", options: ["draft", "final"] }}
      />
    </div>
  );
}

export function Posh() {
  const can = useCan();
  if (!can("posh.manage"))
    return (
      <p role="alert" className="text-sm">
        Only the POSH committee can see this.
      </p>
    );
  return (
    <div className="max-w-5xl space-y-5">
      <PageHeader title="POSH complaints" subtitle="Confidential. Seen only by the committee and stored encrypted." />
      <RecordSection
        title="Complaints"
        path="/posh-complaints"
        canManage
        fields={[
          { key: "received_on", label: "Received on", type: "date" },
          { key: "complainant", label: "Complainant" },
          { key: "respondent", label: "Respondent" },
          { key: "details", label: "What was reported", type: "textarea" },
        ]}
        line={(r) => `${s(r, "received_on")}: ${s(r, "complainant")} about ${s(r, "respondent")}, ${s(r, "status")}`}
      />
      <CloseComplaint />
    </div>
  );
}

function CloseComplaint() {
  return (
    <RecordSection
      title="Outcomes"
      path="/posh-complaints"
      canManage={false}
      fields={[]}
      hint="Outcomes recorded when a complaint was closed."
      line={(r) => `${s(r, "received_on")}: ${s(r, "outcome") || "no outcome yet"}`}
    />
  );
}

export function Letters() {
  const can = useCan();
  const [template, setTemplate] = useState("");
  const [who, setWho] = useState("");
  const people = useQuery({ queryKey: ["records", "/people"], queryFn: async () => (await api<{ results: Row[] }>("/people")).results });
  const templates = useQuery({ queryKey: ["records", "/letter-templates"], queryFn: () => api<Row[]>("/letter-templates") });
  return (
    <div className="max-w-5xl space-y-5">
      <PageHeader title="Letters" subtitle="Write a letter once, then fill it in for any employee." />
      <RecordSection
        title="Templates"
        path="/letter-templates"
        canManage={can("letters.manage")}
        hint="Use {name}, {employee_code}, {designation}, {plant}, {joined_on}, {last_working_day} and {today} where the details should go."
        fields={[{ key: "name", label: "Name" }, { key: "body", label: "Letter text", type: "textarea" }]}
        line={(r) => s(r, "name")}
      />
      {can("people.manage") && (
        <Panel title="Make a letter">
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Template">
              <Select value={template} onChange={(e) => setTemplate(e.target.value)}>
                <option value="">Choose</option>
                {(templates.data ?? []).map((t) => (
                  <option key={t.id} value={t.id}>
                    {s(t, "name")}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="For">
              <Select value={who} onChange={(e) => setWho(e.target.value)}>
                <option value="">Choose</option>
                {(people.data ?? []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {s(p, "employee_code")} {s(p, "full_name")}
                  </option>
                ))}
              </Select>
            </Field>
            {template && who && (
              <a className="text-sm underline" href={`/api/v1/people/${who}/letters/${template}.pdf`}>
                Download letter (PDF)
              </a>
            )}
          </div>
        </Panel>
      )}
    </div>
  );
}

interface Figures {
  headcount: number;
  joined_last_year: number;
  left_last_year: number;
  by_plant: { name: string; count: number }[];
  by_department: { name: string; count: number }[];
  by_type: { name: string; count: number }[];
  by_gender?: { name: string; count: number }[];
  by_tenure?: { name: string; count: number }[];
  monthly?: { month: string; joined: number; left: number }[];
}

export function Analytics() {
  const figures = useQuery({ queryKey: ["analytics"], queryFn: () => api<Figures>("/analytics") });
  const d = figures.data;
  return (
    <div className="max-w-5xl space-y-5">
      <PageHeader title="Analytics" subtitle={d ? `${d.headcount} people today. ${d.joined_last_year} joined and ${d.left_last_year} left in the past year.` : ""} />
      {d &&
        ([["By plant", d.by_plant], ["By department", d.by_department], ["By type", d.by_type], ["By gender", d.by_gender ?? []], ["By time with the company", d.by_tenure ?? []]] as const).map(([title, rows]) => (
          <Panel key={title} title={title}>
            <ul className="space-y-2 text-sm">
              {rows.map((r) => (
                <li key={r.name} className="flex items-center gap-3">
                  <span className="w-28 shrink-0 truncate capitalize sm:w-40">{r.name.replace("_", " ")}</span>
                  {/* the bar fills what is left, so it never pushes past a phone's edge */}
                  <span aria-hidden className="min-w-0 flex-1">
                    <span className="block h-2 rounded-full bg-ink" style={{ width: `${(100 * r.count) / Math.max(d.headcount, 1)}%` }} />
                  </span>
                  <span>{r.count}</span>
                </li>
              ))}
            </ul>
          </Panel>
        ))}
      {d?.monthly && (
        <Panel title="Joined and left, last six months">
          <table className="w-full text-left text-sm tabular-nums">
            <thead>
              <tr className="text-ink-soft">
                <th className="py-1 font-medium">Month</th>
                <th className="py-1 font-medium">Joined</th>
                <th className="py-1 font-medium">Left</th>
              </tr>
            </thead>
            <tbody>
              {d.monthly.map((m) => (
                <tr key={m.month} className="border-t border-line">
                  <td className="py-1">{m.month}</td>
                  <td className="py-1">{m.joined}</td>
                  <td className="py-1">{m.left}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}
    </div>
  );
}
