import type { Variant } from "../lib/status";

/** Pill tag — green/red/bronze/neutral variants. Reference `.tag`.
 * The status → label/variant mapping lives in ../lib/status.ts. */
const VARIANTS: Record<Variant, string> = {
  green: "bg-ok/12 text-ok",
  red: "bg-danger/12 text-danger",
  bronze: "bg-bronze/14 text-bronze",
  neutral: "bg-ink/8 text-muted",
};

export function StatusTag({
  variant,
  children,
}: {
  variant: Variant;
  children: React.ReactNode;
}) {
  return (
    <span
      className={`whitespace-nowrap rounded-full px-2 py-1 text-[11px] font-bold ${VARIANTS[variant]}`}
    >
      {children}
    </span>
  );
}
