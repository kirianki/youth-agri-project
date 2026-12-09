/** Formatting helpers. Money is Decimal on the backend — never float. */
export function fmtMoney(value: string | number | null | undefined, currency = "KES"): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = typeof value === "string" ? Number(value) : value;
  if (Number.isNaN(n)) return String(value);
  return `${currency} ${n.toLocaleString("en-KE", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function fmtDate(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString("en-KE", { timeZone: "Africa/Nairobi", year: "numeric", month: "short", day: "numeric" });
}

export function fmtDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleString("en-KE", { timeZone: "Africa/Nairobi", year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

/** Render any scalar cell value for a table. */
export function fmtCell(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}T/.test(value)) return fmtDateTime(value);
  if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)) return fmtDate(value);
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export function displayName(row: Record<string, unknown>): string {
  const first = row.first_name as string | undefined;
  const last = row.last_name as string | undefined;
  if (first || last) return [first, last].filter(Boolean).join(" ");
  return String(row.name ?? row.title ?? row.code ?? row.id ?? "—");
}
