export interface AttributeRow {
  key: string;
  value: string;
}

export function attributesToRows(attributes: Record<string, string> | null | undefined): AttributeRow[] {
  if (!attributes) return [];
  return Object.entries(attributes).map(([key, value]) => ({ key, value: String(value) }));
}

// Blank/whitespace-only rows are dropped rather than sent as junk keys; an
// empty result becomes `null` (not `{}`) so "no specifications" round-trips
// the same way it's stored.
export function rowsToAttributes(rows: AttributeRow[]): Record<string, string> | null {
  const entries = rows
    .map((row) => [row.key.trim(), row.value.trim()] as [string, string])
    .filter(([key, value]) => key.length > 0 && value.length > 0);
  return entries.length > 0 ? Object.fromEntries(entries) : null;
}

export function ProductAttributesEditor({
  rows,
  onChange,
}: {
  rows: AttributeRow[];
  onChange: (rows: AttributeRow[]) => void;
}) {
  function updateRow(index: number, field: "key" | "value", value: string) {
    onChange(rows.map((row, i) => (i === index ? { ...row, [field]: value } : row)));
  }

  function removeRow(index: number) {
    onChange(rows.filter((_, i) => i !== index));
  }

  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm font-medium">Xususiyatlar (ixtiyoriy)</p>
      {rows.map((row, i) => (
        <div key={i} className="flex gap-2">
          <input
            className="w-2/5 rounded border px-3 py-2 text-sm"
            placeholder="Masalan: Brend"
            value={row.key}
            onChange={(e) => updateRow(i, "key", e.target.value)}
          />
          <input
            className="flex-1 rounded border px-3 py-2 text-sm"
            placeholder="Masalan: Samsung"
            value={row.value}
            onChange={(e) => updateRow(i, "value", e.target.value)}
          />
          <button
            type="button"
            onClick={() => removeRow(i)}
            aria-label="Xususiyatni o'chirish"
            className="rounded px-2 text-sm text-red-600 hover:bg-red-50"
          >
            ✕
          </button>
        </div>
      ))}
      <button
        type="button"
        onClick={() => onChange([...rows, { key: "", value: "" }])}
        className="w-fit rounded border px-3 py-1.5 text-sm text-neutral-600 hover:bg-neutral-100"
      >
        + Xususiyat qo'shish
      </button>
    </div>
  );
}
