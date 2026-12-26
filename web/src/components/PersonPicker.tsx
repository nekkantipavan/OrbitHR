import { useState } from "react";
import { usePeople } from "../api/hooks";
import { Field, inputClass } from "./Form";

/** Search by name or code, then choose from the matches. Calls onChange with the person's id. */
export function PersonPicker({ value, onChange, error }: { value: string; onChange: (id: string) => void; error?: string }) {
  const [search, setSearch] = useState("");
  const people = usePeople(search, 1);
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <Field label="Find employee">
        <input
          className={inputClass}
          value={search}
          placeholder="Name or employee code"
          onChange={(e) => setSearch(e.target.value)}
        />
      </Field>
      <Field label="Employee" error={error}>
        <select className={inputClass} value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">Choose an employee</option>
          {people.data?.results.map((p) => (
            <option key={p.id} value={p.id}>
              {p.full_name} ({p.employee_code})
            </option>
          ))}
        </select>
      </Field>
    </div>
  );
}
