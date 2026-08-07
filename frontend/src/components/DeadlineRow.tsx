import type { ReactNode } from "react";
import { StatusTag } from "./StatusTag";

/** Deadline row — title + meta left, StatusTag right. Reference `.deadline-row`.

 * `actions` is an optional slot for the inline create/edit controls on the
 * file detail page (spec 013); the Süreler list passes none, so it stays a
 * plain read-only row there. */
export function DeadlineRow({
  title,
  meta,
  statusLabel,
  statusVariant,
  actions,
}: {
  title: string;
  meta?: string;
  statusLabel: string;
  statusVariant: React.ComponentProps<typeof StatusTag>["variant"];
  actions?: ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-2xl border border-line bg-card p-3.5">
      <div className="min-w-0">
        <p className="truncate text-sm font-semibold text-ink">{title}</p>
        {meta && <p className="truncate text-xs text-muted">{meta}</p>}
      </div>
      <div className="flex shrink-0 items-center gap-2">
        {actions}
        <StatusTag variant={statusVariant}>{statusLabel}</StatusTag>
      </div>
    </div>
  );
}
