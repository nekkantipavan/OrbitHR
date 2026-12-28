import { downloadCsv } from "../lib/csv";
import { ghostButtonClass } from "./Form";

type Cell = string | number | null | undefined;

/**
 * Saves the rows on screen as a spreadsheet file, or prints the page so it can be saved as a PDF
 * (the browser's print dialog has "Save as PDF"). Nothing is offered when there is nothing to save.
 */
export function ExportCsv({ name, header, rows }: { name: string; header: string[]; rows: Cell[][] }) {
  if (rows.length === 0) return null;
  return (
    <div className="mb-3 flex flex-wrap gap-2 print:hidden">
      <button type="button" className={ghostButtonClass} onClick={() => downloadCsv(`${name}.csv`, header, rows)}>
        Export CSV
      </button>
      <button type="button" className={ghostButtonClass} onClick={() => window.print()}>
        Save as PDF
      </button>
    </div>
  );
}
