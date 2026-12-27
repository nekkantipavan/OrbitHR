import { downloadCsv } from "../lib/csv";
import { ghostButtonClass } from "./Form";

type Cell = string | number | null | undefined;

/** Saves the rows on screen as a spreadsheet file. Nothing is offered when there is nothing to save. */
export function ExportCsv({ name, header, rows }: { name: string; header: string[]; rows: Cell[][] }) {
  if (rows.length === 0) return null;
  return (
    <button type="button" className={`${ghostButtonClass} mb-3`} onClick={() => downloadCsv(`${name}.csv`, header, rows)}>
      Export CSV
    </button>
  );
}
