import { useState } from "react";
import { Link } from "react-router-dom";
import { useOrgChart, usePlants, type ChartPerson, type OrgChart } from "../api/hooks";
import { Field, FormError, Panel } from "../components/Form";
import { PageHeader, Select } from "../components/ui";

type Unit = OrgChart["units"][number];

export function OrgChartPage() {
  const plants = usePlants();
  const [chosen, setChosen] = useState("");
  const plant = chosen || (plants.data?.[0]?.id ?? "");
  const chart = useOrgChart(plant);
  const units = chart.data?.units ?? [];
  const ids = new Set(units.map((u) => u.id));
  return (
    <div className="max-w-5xl space-y-5">
      <PageHeader title="Org chart" subtitle={chart.data ? `${chart.data.total} people working today` : ""} />
      <Field label="Plant">
        <Select value={plant} onChange={(e) => setChosen(e.target.value)}>
          {(plants.data ?? []).map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </Select>
      </Field>
      <FormError message={chart.error?.message} />
      {units
        .filter((u) => !u.parent || !ids.has(u.parent))
        .map((u) => (
          <Panel key={u.id} title={u.name}>
            <Branch unit={u} units={units} />
          </Panel>
        ))}
      {!!chart.data?.unassigned.length && (
        <Panel title="No department">
          <People people={chart.data.unassigned} />
        </Panel>
      )}
    </div>
  );
}

function Branch({ unit, units }: { unit: Unit; units: Unit[] }) {
  return (
    <>
      <People people={unit.people} />
      {units
        .filter((u) => u.parent === unit.id)
        .map((u) => (
          <section key={u.id} className="mt-3 border-l-2 border-line pl-4">
            <h3 className="text-sm font-semibold">{u.name}</h3>
            <Branch unit={u} units={units} />
          </section>
        ))}
    </>
  );
}

function People({ people }: { people: ChartPerson[] }) {
  if (people.length === 0) return <p className="text-sm text-ink-soft">No one directly here.</p>;
  return (
    <ul className="grid gap-2 text-sm sm:grid-cols-3">
      {people.map((p) => (
        <li key={p.id} className="rounded-panel border border-line px-3 py-2">
          <Link to={`/employees/${p.id}`} className="font-medium hover:underline">
            {p.name}
          </Link>
          <span className="block text-ink-soft">{p.designation}</span>
        </li>
      ))}
    </ul>
  );
}
