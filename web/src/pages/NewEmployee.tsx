import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { useCreatePerson, useOrgLists } from "../api/hooks";
import { buttonClass, Field, FormError, inputClass, Panel } from "../components/Form";
import { PageHeader } from "../components/ui";

const fieldsOf = (error: unknown): Record<string, string> => (error instanceof ApiError ? error.fields : {});

const EMPTY = {
  employee_code: "",
  first_name: "",
  last_name: "",
  date_of_birth: "",
  gender: "",
  joined_on: "",
  designation: "",
  plant: "",
  org_unit: "",
};

/** Adds a person together with their first job, so a login limited to some plants can find them afterwards. */
export function NewEmployee() {
  const navigate = useNavigate();
  const create = useCreatePerson();
  const { units, designations, plants } = useOrgLists(true);
  const [form, setForm] = useState(EMPTY);
  const errors = fieldsOf(create.error);
  const set = (key: keyof typeof EMPTY) => ({
    value: form[key],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setForm({ ...form, [key]: e.target.value, ...(key === "plant" ? { org_unit: "" } : {}) }),
  });
  const departments = units.filter((u) => u.plant === form.plant);

  return (
    <div>
      <PageHeader title="Add employee" subtitle="Enter who they are and the job they start in. Shifts and pay come after." />
      <Panel title="New employee">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const { designation, plant, org_unit, ...person } = form;
            create.mutate(
              {
                ...person,
                date_of_birth: person.date_of_birth || null,
                joined_on: person.joined_on || null,
                job: { designation, plant, org_unit: org_unit || null },
              },
              { onSuccess: (made) => navigate(`/employees/${made.id}?tab=equipment`) },
            );
          }}
          className="grid gap-3 sm:grid-cols-2"
          noValidate
        >
          <Field label="Employee code" error={errors.employee_code}>
            <input className={inputClass} {...set("employee_code")} />
          </Field>
          <span className="hidden sm:block" />
          <Field label="First name" error={errors.first_name}>
            <input className={inputClass} {...set("first_name")} />
          </Field>
          <Field label="Last name" error={errors.last_name}>
            <input className={inputClass} {...set("last_name")} />
          </Field>
          <Field label="Date of birth" error={errors.date_of_birth}>
            <input type="date" className={inputClass} {...set("date_of_birth")} />
          </Field>
          <Field label="Gender" error={errors.gender}>
            <select className={inputClass} {...set("gender")}>
              <option value="">Not set</option>
              <option value="female">Female</option>
              <option value="male">Male</option>
              <option value="other">Other</option>
            </select>
          </Field>
          <Field label="Joined on (the job starts this day)" error={errors.joined_on}>
            <input type="date" className={inputClass} {...set("joined_on")} />
          </Field>
          <span className="hidden sm:block" />
          <Field label="Plant" error={errors.plant}>
            <select className={inputClass} {...set("plant")}>
              <option value="">Choose</option>
              {plants.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Designation" error={errors.designation}>
            <select className={inputClass} {...set("designation")}>
              <option value="">Choose</option>
              {designations.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Department (optional)" error={errors.org_unit}>
            <select className={inputClass} {...set("org_unit")} disabled={!form.plant}>
              <option value="">Not set</option>
              {departments.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name}
                </option>
              ))}
            </select>
          </Field>
          <div className="sm:col-span-2">
            <button type="submit" disabled={create.isPending} className={buttonClass}>
              Add employee
            </button>
            {create.isError && !Object.keys(errors).length && <FormError message={create.error.message} />}
          </div>
        </form>
      </Panel>
    </div>
  );
}
