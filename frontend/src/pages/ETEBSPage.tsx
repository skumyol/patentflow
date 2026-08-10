import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { AppShell } from "../components/AppShell";
import { apiClient } from "../lib/apiClient";
import type {
  ETEBSInboxRow,
  ETEBSPullResponse,
  ETEBSStatus,
  ETEBSTokenAck,
} from "../types";

/**
 * ETEBS tebliğ integration page (spec 025).
 *
 * Two states matching the customer's morning workflow (ADR-0011):
 * - Not connected: paste today's 24h ETEBS token
 * - Connected: countdown, pull button, summary, and tebliğ inbox
 *
 * The pull runs asynchronously in a Procrastinate worker. The inbox
 * auto-refreshes (poll every 10s for 2 minutes after a pull) so the
 * operator sees documents appear as the background task processes them.
 */
export function ETEBSPage() {
  const [status, setStatus] = useState<ETEBSStatus | null>(null);
  const [inbox, setInbox] = useState<ETEBSInboxRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [tokenInput, setTokenInput] = useState("");
  const [connecting, setConnecting] = useState(false);
  const [pulling, setPulling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pullResult, setPullResult] = useState<string | null>(null);
  const [polling, setPolling] = useState(false);

  const fetchStatus = useCallback(() => {
    return apiClient
      .get<ETEBSStatus>("/etebs/status")
      .then((s) => setStatus(s))
      .catch(() => setError("ETEBS durumu yüklenemedi."));
  }, []);

  const fetchInbox = useCallback(() => {
    return apiClient
      .get<ETEBSInboxRow[]>("/etebs/inbox")
      .then((rows) => setInbox(rows))
      .catch(() => {});
  }, []);

  useEffect(() => {
    let stale = false;
    Promise.all([fetchStatus(), fetchInbox()]).finally(() => {
      if (!stale) setLoading(false);
    });
    return () => {
      stale = true;
    };
  }, [fetchStatus, fetchInbox]);

  // Auto-refresh inbox after a pull: poll every 10s for 2 minutes.
  useEffect(() => {
    if (!polling) return;
    const interval = setInterval(() => {
      fetchInbox().then(() => fetchStatus());
    }, 10_000);
    const timeout = setTimeout(() => setPolling(false), 120_000);
    return () => {
      clearInterval(interval);
      clearTimeout(timeout);
    };
  }, [polling, fetchInbox, fetchStatus]);

  async function handleConnect() {
    if (!tokenInput.trim()) return;
    setConnecting(true);
    setError(null);
    try {
      await apiClient.post<ETEBSTokenAck>("/etebs/token", {
        token: tokenInput.trim(),
      });
      setTokenInput("");
      await fetchStatus();
    } catch {
      setError("Token kaydedilemedi. Tekrar deneyin.");
    } finally {
      setConnecting(false);
    }
  }

  async function handlePull() {
    setPulling(true);
    setError(null);
    setPullResult(null);
    try {
      const result = await apiClient.post<ETEBSPullResponse>("/etebs/pull");
      setPullResult(result.message);
      setPolling(true);
    } catch {
      setError(
        "Tebliğ çekme işlemi başlatılamadı. Token süresi dolmuş olabilir.",
      );
    } finally {
      setPulling(false);
    }
  }

  if (loading) {
    return (
      <AppShell>
        <div className="mx-auto max-w-3xl px-5 py-6">
          <p className="text-sm text-muted">Yükleniyor...</p>
        </div>
      </AppShell>
    );
  }

  const connected = status?.connected ?? false;

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl px-5 py-6">
        <h1 className="mb-6 text-xl font-semibold tracking-tight text-ink">
          E-Tebligat
        </h1>

        {error && (
          <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-danger">
            {error}
          </p>
        )}

        {/* Not connected: token paste form */}
        {!connected && (
          <section className="rounded-[22px] border border-line bg-card p-6 shadow-sm">
            <h2 className="mb-2 text-sm font-semibold text-ink">
              Bugünün ETEBS Web Servis Token'i
            </h2>
            <p className="mb-4 text-xs text-muted">
              Token, ETEBS arayüzünden e-imza ile alınır ve 24 saat geçerlidir.
              PatentFlow, e-imza adımına hiçbir zaman dokunmaz — sadece token'ı
              alıp tebligatları çeker.
            </p>
            {status?.token_set_at && (
              <p className="mb-3 rounded-xl bg-amber-50 p-3 text-xs text-amber-800">
                Token süresi doldu. Yeni token alıp tekrar bağlayın.
              </p>
            )}
            <div className="flex gap-2">
              <input
                type="text"
                value={tokenInput}
                onChange={(e) => setTokenInput(e.target.value)}
                placeholder="ETEBS token (GUID)"
                className="flex-1 rounded-2xl border border-line bg-white px-4 py-2.5 text-sm text-ink placeholder:text-muted/60 focus:border-accent focus:outline-none"
                autoComplete="off"
                spellCheck={false}
              />
              <button
                type="button"
                onClick={handleConnect}
                disabled={connecting || !tokenInput.trim()}
                className="rounded-2xl bg-accent px-6 py-2.5 font-medium text-cream hover:bg-accent/90 disabled:opacity-60"
              >
                {connecting ? "Bağlanıyor..." : "Bağlan"}
              </button>
            </div>
          </section>
        )}

        {/* Connected: dashboard with pull + inbox */}
        {connected && (
          <>
            {/* Status + pull card */}
            <section className="mb-4 rounded-[22px] border border-line bg-card p-6 shadow-sm">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <span className="rounded-full bg-green-100 px-2.5 py-0.5 text-xs font-medium text-green-700">
                    Bağlı
                  </span>
                  {status?.expires_at && (
                    <span className="ml-2 text-xs text-muted">
                      Token {formatCountdown(status.expires_at)} içinde sona
                      eriyor
                    </span>
                  )}
                </div>
              </div>

              <button
                type="button"
                onClick={handlePull}
                disabled={pulling}
                className="w-full rounded-2xl bg-accent py-2.5 font-medium text-cream hover:bg-accent/90 disabled:opacity-60"
              >
                {pulling ? "Çekiliyor..." : "Bugünün tebligatlarını çek"}
              </button>

              {pullResult && (
                <p className="mt-3 rounded-xl bg-green-50 p-3 text-sm text-green-700">
                  {pullResult}
                </p>
              )}

              {status?.last_pull_summary && (
                <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div className="rounded-2xl bg-green-50 p-3 text-center">
                    <div className="text-2xl font-semibold text-green-700">
                      {status.last_pull_summary.ingested}
                    </div>
                    <div className="text-xs text-green-600">Alındı</div>
                  </div>
                  <div className="rounded-2xl bg-gray-50 p-3 text-center">
                    <div className="text-2xl font-semibold text-gray-600">
                      {status.last_pull_summary.skipped}
                    </div>
                    <div className="text-xs text-gray-500">Atlandı</div>
                  </div>
                  <div className="rounded-2xl bg-red-50 p-3 text-center">
                    <div className="text-2xl font-semibold text-red-700">
                      {status.last_pull_summary.failed}
                    </div>
                    <div className="text-xs text-red-600">Başarısız</div>
                  </div>
                </div>
              )}
            </section>

            {/* Inbox table */}
            <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
              <h2 className="mb-3 px-2 text-sm font-semibold text-ink">
                Tebligat Kutusu ({inbox.length})
              </h2>
              {inbox.length === 0 ? (
                <p className="px-2 py-8 text-center text-sm text-muted">
                  Henüz tebligat yok. "Bugünün tebligatlarını çek" butonuna
                  basın.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-line text-left text-xs text-muted">
                        <th className="px-2 py-2 font-medium">Belge</th>
                        <th className="px-2 py-2 font-medium">Dosya</th>
                        <th className="px-2 py-2 font-medium">Müvekkil</th>
                        <th className="px-2 py-2 font-medium">Aksiyon</th>
                        <th className="px-2 py-2 font-medium">Son tarih</th>
                        <th className="px-2 py-2 font-medium">Durum</th>
                      </tr>
                    </thead>
                    <tbody>
                      {inbox.map((row) => (
                        <tr
                          key={row.document_id}
                          className="border-b border-line/50"
                        >
                          <td className="px-2 py-2.5">
                            <div className="font-medium text-ink">
                              {row.evrak_no}
                            </div>
                            <div className="text-xs text-muted">
                              {row.belge_aciklamasi}
                            </div>
                          </td>
                          <td className="px-2 py-2.5">
                            {row.file_id ? (
                              <Link
                                to={`/files/${row.file_id}`}
                                className="text-accent hover:underline"
                              >
                                {row.application_no ?? row.dosya_no}
                              </Link>
                            ) : (
                              <span className="text-muted">{row.dosya_no}</span>
                            )}
                            <div className="text-xs text-muted">
                              {row.dosya_turu}
                            </div>
                          </td>
                          <td className="px-2 py-2.5 text-muted">
                            {row.applicant ?? "—"}
                          </td>
                          <td className="px-2 py-2.5 text-muted">
                            {row.action_hint ?? "—"}
                          </td>
                          <td className="px-2 py-2.5 text-muted">
                            {row.deadline_date ?? "—"}
                          </td>
                          <td className="px-2 py-2.5">
                            <ReviewStateTag state={row.review_state} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </AppShell>
  );
}

function ReviewStateTag({ state }: { state: ETEBSInboxRow["review_state"] }) {
  const styles: Record<ETEBSInboxRow["review_state"], string> = {
    needs_review: "bg-amber-100 text-amber-700",
    ready: "bg-green-100 text-green-700",
    urgent: "bg-red-100 text-red-700",
  };
  const labels: Record<ETEBSInboxRow["review_state"], string> = {
    needs_review: "İnceleme",
    ready: "Hazır",
    urgent: "Acil",
  };
  return (
    <span
      className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${styles[state]}`}
    >
      {labels[state]}
    </span>
  );
}

function formatCountdown(expiresAt: string): string {
  const now = Date.now();
  const expires = new Date(expiresAt).getTime();
  const diff = expires - now;
  if (diff <= 0) return "sona erdi";
  const hours = Math.floor(diff / 3_600_000);
  const minutes = Math.floor((diff % 3_600_000) / 60_000);
  return `${hours}s ${minutes}d`;
}
