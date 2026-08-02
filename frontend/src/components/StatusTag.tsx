/** Pill tag — green/red/bronze variants. Reference `.tag`.
 * Replaces the ad-hoc statusBadge() in FileDetailPage. */
type Variant = "green" | "red" | "bronze";

const VARIANTS: Record<Variant, string> = {
  green: "bg-ok/12 text-ok",
  red: "bg-danger/12 text-danger",
  bronze: "bg-bronze/14 text-bronze",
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

/** Convenience: map a document processed_status to the right variant + label. */
export function statusTagFor(status: string) {
  const map: Record<string, { variant: Variant; label: string }> = {
    pending: { variant: "bronze", label: "İşleniyor" },
    processed: { variant: "green", label: "İşlendi" },
    failed: { variant: "red", label: "İşlenemedi" },
  };
  return map[status] ?? { variant: "bronze" as Variant, label: status };
}
