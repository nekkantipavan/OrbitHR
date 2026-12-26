import { useEffect, useState } from "react";
import { useOrgLists } from "../api/hooks";
import { inputClass } from "./Form";

/** The plant a screen is about: starts on the first plant and can be changed. */
export function usePlantChoice() {
  const { plants } = useOrgLists(true);
  const [plant, setPlant] = useState("");
  useEffect(() => {
    if (!plant && plants.length) setPlant(plants[0].id);
  }, [plant, plants]);
  return { plant, setPlant, plants };
}

export function PlantSelect({
  plant,
  setPlant,
  plants,
}: {
  plant: string;
  setPlant: (id: string) => void;
  plants: { id: string; name: string }[];
}) {
  return (
    <label className="text-sm font-medium">
      Plant
      <select className={`${inputClass} min-w-48`} value={plant} onChange={(e) => setPlant(e.target.value)}>
        {plants.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
      </select>
    </label>
  );
}
