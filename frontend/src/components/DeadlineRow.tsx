import { StatusTag } from "./StatusTag";

/** Deadline row — title + meta left, StatusTag right. Reference `.deadline-row`. */
export function DeadlineRow({
  title,
  meta,
  statusLabel,
  statusVariant,
}: {
  title: string;
  meta?: string;
  statusLabel: string;
  statusVariant: React.ComponentProps<typeof StatusTag>["variant"];
}) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-2xl border border-line bg-card p-3.5">
      <div className="min-w-0">
        <p className="truncate text-sm font-semibold text-ink">{title}</p>
        {meta && <p className="truncate text-xs text-muted">{meta}</p>}
      </div>
      <StatusTag variant={statusVariant}>{statusLabel}</StatusTag>
    </div>
  );
}
