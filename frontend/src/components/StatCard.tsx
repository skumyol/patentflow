/** Stat card — ui-label (uppercase, muted, tracked) + ui-num (extrabold, tight).
 * Reference `.ui-card` / `.ui-label` / `.ui-num`. */
export function StatCard({
  label,
  value,
}: {
  label: string;
  value: number | string;
}) {
  return (
    <div className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
      <p className="mb-1 text-[11px] font-bold uppercase tracking-[0.08em] text-muted">
        {label}
      </p>
      <p className="text-2xl font-extrabold tracking-tight text-ink">{value}</p>
    </div>
  );
}
