const INDIA = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** "12000.00" as "₹12,000.00" with Indian digit grouping. */
export function rupees(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "-";
  return `₹${INDIA.format(Number(value))}`;
}

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
export const monthName = (month: number, year: number) => `${MONTHS[month - 1]} ${year}`;
