import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { AppShell } from "../components/AppShell";
import { apiClient } from "../lib/apiClient";
import {
  auditActionLabel,
  auditTargetTypeLabel,
  formatDateTime,
} from "../lib/status";
import type { AuditEvent } from "../types";

/** Staff-only audit log view (spec 014). Reads `GET /audit` with optional
 * `target_type` / `action` / `target_id` filters. The `target_id` filter is
 * driven by the query string, so a "Denetim" link on a file page opens this
 * pre-filtered to that file. */

const TARGET_FILTERS = [
  { value: "", label: "Tümü" },
  { value: "patent_file", label: "Dosya" },
  { value: "deadline", label: "Süre" },
  { value: "document", label: "Belge" },
  { value: "ai_draft", label: "Taslak" },
  { value: "user", label: "Müvekkil" },
];

export function AuditPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const targetType = searchParams.get("target_type") ?? "";
  const targetId = searchParams.get("target_id") ?? "";

  useEffect(() => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams();
    if (targetType) params.set("target_type", targetType);
    if (targetId) params.set("target_id", targetId);
    const query = params.toString() ? `?${params}` : "";

    let stale = false;
    apiClient
      .get<AuditEvent[]>(`/audit${query}`)
      .then((result) => {
        if (!stale) setEvents(result);
      })
      .catch(() => {
        if (!stale) setError("Denetim kayıtları yüklenemedi.");
      })
      .finally(() => {
        if (!stale) setLoading(false);
      });
    return () => {
      stale = true;
    };
  }, [targetType, targetId]);

  function setTargetTypeFilter(value: string) {
    // Changing the type clears the drilled-in target_id — a target_id without
    // its matching type is meaningless, and keeping it would silently filter
    // to nothing under the new type.
    const next = new URLSearchParams();
    if (value) next.set("target_type", value);
    setSearchParams(next);
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl px-5 py-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-xl font-semibold tracking-tight text-ink">
            Denetim
          </h1>
          <div className="flex gap-1.5">
            {TARGET_FILTERS.map((filter) => (
              <button
                key={filter.value}
                type="button"
                onClick={() => setTargetTypeFilter(filter.value)}
                className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                  targetType === filter.value
                    ? "bg-accent text-cream"
                    : "border border-line bg-card text-muted hover:text-ink"
                }`}
              >
                {filter.label}
              </button>
            ))}
          </div>
        </div>

        {/* When drilled in from a file, show which one so the filter isn't a
            mystery. */}
        {targetId && targetType === "patent_file" && (
          <p className="mb-3 text-xs text-muted">
            <Link
              to={`/files/${targetId}`}
              className="text-accent hover:underline"
            >
              ← Dosyaya dön
            </Link>
          </p>
        )}

        {loading ? (
          <p className="text-sm text-muted">Yükleniyor...</p>
        ) : error ? (
          <p className="text-sm text-danger">{error}</p>
        ) : events.length === 0 ? (
          <p className="rounded-[22px] border border-line bg-card p-8 text-center text-sm text-muted">
            Henüz denetim kaydı yok.
          </p>
        ) : (
          <div className="overflow-hidden rounded-[22px] border border-line bg-card">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-line text-left text-[11px] uppercase tracking-[0.08em] text-muted">
                  <th className="px-4 py-2.5 font-bold">Zaman</th>
                  <th className="px-4 py-2.5 font-bold">Kullanıcı</th>
                  <th className="px-4 py-2.5 font-bold">İşlem</th>
                  <th className="px-4 py-2.5 font-bold">Hedef</th>
                </tr>
              </thead>
              <tbody>
                {events.map((event) => (
                  <tr
                    key={event.id}
                    className="border-b border-line last:border-b-0"
                  >
                    <td className="whitespace-nowrap px-4 py-2.5 text-xs text-muted">
                      {formatDateTime(event.created_at)}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-ink">
                      {event.actor_email ?? "Sistem"}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-ink">
                      {auditActionLabel(event.action)}
                    </td>
                    <td className="px-4 py-2.5 text-xs">
                      {event.target_type === "patent_file" &&
                      event.target_id ? (
                        <Link
                          to={`/files/${event.target_id}`}
                          className="text-accent hover:underline"
                        >
                          {auditTargetTypeLabel(event.target_type)}
                        </Link>
                      ) : (
                        <span className="text-muted">
                          {auditTargetTypeLabel(event.target_type)}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AppShell>
  );
}
