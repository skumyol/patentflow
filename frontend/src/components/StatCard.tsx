/** Stat card — ui-label (uppercase, muted, tracked) + ui-num (extrabold, tight).
 * Reference `.ui-card` / `.ui-label` / `.ui-num`. Supports optional color
 * variants for danger/accent highlighting. */

type Variant = "default" | "danger" | "accent" | "bronze";

const VARIANT_COLORS: Record<Variant, string> = {
  default: "text-ink",
  danger: "text-danger",
  accent: "text-accent",
  bronze: "text-bronze",
};

export function StatCard({
  label,
  value,
  variant = "default",
}: {
  label: string;
  value: number | string;
  variant?: Variant;
}) {
  return (
    <div className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
      <p className="mb-1 text-[11px] font-bold uppercase tracking-[0.08em] text-muted">
        {label}
      </p>
      <p
        className={`text-2xl font-extrabold tracking-tight ${VARIANT_COLORS[variant]}`}
      >
        {value}
      </p>
    </div>
  );
}
