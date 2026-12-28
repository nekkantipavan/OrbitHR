import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { monthName, rupees } from "../lib/money";
import { ExportCsv } from "./ExportCsv";
import { Select } from "./ui";

type Statement = {
  financial_year: string;
  months: { year: number; month: number; gross: string; pf: string; tds: string; deductions: string; net: string }[];
  totals: { gross: string; pf: string; tds: string; deductions: string; net: string };
  note: string;
};

/** A year's pay and tax from approved payslips. `path` is the statement endpoint without the year. */
export function TaxStatement({ path }: { path: string }) {
  const now = new Date();
  const current = now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1;
  const [year, setYear] = useState(current);
  const data = useQuery({ queryKey: ["tax-statement", path, year], queryFn: () => api<Statement>(`${path}?year=${year}`) });
  const rows = data.data?.months ?? [];
  return (
    <section className="py-2">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-base font-semibold">Tax statement</h2>
        <Select aria-label="Financial year" value={String(year)} onChange={(e) => setYear(Number(e.target.value))}>
          {[current, current - 1, current - 2].map((y) => (
            <option key={y} value={y}>{`${y}-${String((y + 1) % 100).padStart(2, "0")}`}</option>
          ))}
        </Select>
      </div>
      {data.isError && <p role="alert" className="text-sm">The statement could not be loaded.</p>}
      {data.data && rows.length === 0 && <p className="text-sm text-ink-soft">No approved payslips in this year.</p>}
      {rows.length > 0 && data.data && (
        <>
          <ExportCsv
            name={`tax-statement-${data.data.financial_year}`}
            header={["Month", "Gross", "Provident Fund", "Income tax (TDS)", "Total deductions", "Net pay"]}
            rows={[
              ...rows.map((m) => [monthName(m.month, m.year), m.gross, m.pf, m.tds, m.deductions, m.net]),
              ["Total", data.data.totals.gross, data.data.totals.pf, data.data.totals.tds, data.data.totals.deductions, data.data.totals.net],
            ]}
          />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm tabular-nums">
              <thead className="text-ink-soft">
                <tr>
                  <th className="py-2 pr-4 font-medium">Month</th>
                  <th className="py-2 pr-4 font-medium">Gross</th>
                  <th className="py-2 pr-4 font-medium">Provident Fund</th>
                  <th className="py-2 pr-4 font-medium">Income tax</th>
                  <th className="py-2 pr-4 font-medium">Net pay</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map((m) => (
                  <tr key={`${m.year}-${m.month}`}>
                    <td className="py-2 pr-4">{monthName(m.month, m.year)}</td>
                    <td className="py-2 pr-4">{rupees(m.gross)}</td>
                    <td className="py-2 pr-4">{rupees(m.pf)}</td>
                    <td className="py-2 pr-4">{rupees(m.tds)}</td>
                    <td className="py-2 pr-4">{rupees(m.net)}</td>
                  </tr>
                ))}
                <tr className="font-semibold">
                  <td className="py-2 pr-4">Total</td>
                  <td className="py-2 pr-4">{rupees(data.data.totals.gross)}</td>
                  <td className="py-2 pr-4">{rupees(data.data.totals.pf)}</td>
                  <td className="py-2 pr-4">{rupees(data.data.totals.tds)}</td>
                  <td className="py-2 pr-4">{rupees(data.data.totals.net)}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-sm text-ink-soft">{data.data.note}</p>
        </>
      )}
    </section>
  );
}
