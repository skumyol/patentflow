/** Horizontal bar chart for categorized counts. Each entry gets a labeled
 * bar proportional to the max value, with a count on the right. Used by
 * ReportsPage and AnalyticsPage for status/type distributions. */

export function BarChart({
  title,
  data,
  colorMap,
  labelFn,
}: {
  title: string;
  data: Record<string, number>;
  colorMap: Record<string, string>;
  labelFn: (key: string) => string;
}) {
  const entries = Object.entries(data).filter(([, v]) => v > 0);
  const max = Math.max(...entries.map(([, v]) => v), 1);

  return (
    <div className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
      <h3 className="mb-3 text-sm font-semibold text-ink">{title}</h3>
      {entries.length === 0 ? (
        <p className="text-xs text-muted">Veri yok.</p>
      ) : (
        <div className="space-y-2">
          {entries.map(([key, value]) => (
            <div key={key} className="flex items-center gap-3">
              <span className="w-28 shrink-0 truncate text-xs text-muted">
                {labelFn(key)}
              </span>
              <div className="h-5 flex-1 overflow-hidden rounded-full bg-cream/30">
                <div
                  className={`h-full rounded-full ${colorMap[key] ?? "bg-accent"}`}
                  style={{ width: `${(value / max) * 100}%` }}
                />
              </div>
              <span className="w-8 shrink-0 text-right text-xs font-semibold text-ink">
                {value}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
