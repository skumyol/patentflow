import { useEffect, useState } from "react";
import { AppShell } from "../components/AppShell";
import { apiClient } from "../lib/apiClient";
import type { ETEBSPullResponse, ETEBSStatus } from "../types";

/**
 * ETEBS tebliğ integration page (spec 019).
 *
 * Staff-only. Shows whether the ETEBS token is configured and lets the
 * user trigger a manual pull of daily tebliğ from TÜRKPATENT. The pull
 * runs asynchronously in a Procrastinate worker — this page just enqueues
 * it and shows the confirmation. Ingested tebliğ appear as documents on
 * the relevant matter's file detail page.
 */
export function ETEBSPage() {
  const [status, setStatus] = useState<ETEBSStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [pulling, setPulling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pullResult, setPullResult] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    apiClient
      .get<ETEBSStatus>("/etebs/status")
      .then((result) => {
        if (!stale) setStatus(result);
      })
      .catch(() => {
        if (!stale) setError("ETEBS durumu yüklenemedi.");
      })
      .finally(() => {
        if (!stale) setLoading(false);
      });
    return () => {
      stale = true;
    };
  }, []);

  async function handlePull() {
    setPulling(true);
    setError(null);
    setPullResult(null);
    try {
      const result = await apiClient.post<ETEBSPullResponse>("/etebs/pull");
      setPullResult(result.message);
    } catch {
      setError(
        "Tebliğ çekme işlemi başlatılamadı. ETEBS token yapılandırılmamış olabilir.",
      );
    } finally {
      setPulling(false);
    }
  }

  if (loading) {
    return (
      <AppShell>
        <div className="mx-auto max-w-2xl px-5 py-6">
          <p className="text-sm text-muted">Yükleniyor...</p>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-2xl px-5 py-6">
        <h1 className="mb-6 text-xl font-semibold tracking-tight text-ink">
          E-Tebligat
        </h1>

        {/* Status card */}
        <section className="mb-4 rounded-[22px] border border-line bg-card p-6 shadow-sm">
          <h2 className="mb-3 text-sm font-semibold text-ink">Durum</h2>
          <dl className="space-y-2 text-sm">
            <div className="flex items-center justify-between">
              <dt className="text-muted">Token</dt>
              <dd>
                {status?.token_configured ? (
                  <span className="rounded-full bg-green-100 px-2.5 py-0.5 text-xs font-medium text-green-700">
                    Yapılandırılmış
                  </span>
                ) : (
                  <span className="rounded-full bg-red-100 px-2.5 py-0.5 text-xs font-medium text-red-700">
                    Yapılandırılmamış
                  </span>
                )}
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-muted">Servis</dt>
              <dd className="font-mono text-xs text-ink">
                {status?.base_url ?? "—"}
              </dd>
            </div>
          </dl>
          {!status?.token_configured && (
            <p className="mt-3 rounded-xl bg-amber-50 p-3 text-xs text-amber-800">
              ETEBS token yapılandırılmamış. Sistem yöneticisinden token
              girmesini isteyin. Token, ETEBS arayüzünden e-imza ile alınır ve
              24 saat geçerlidir.
            </p>
          )}
        </section>

        {/* Pull card */}
        <section className="rounded-[22px] border border-line bg-card p-6 shadow-sm">
          <h2 className="mb-1 text-sm font-semibold text-ink">Tebliğ çek</h2>
          <p className="mb-4 text-xs text-muted">
            TÜRKPATENT ETEBS kutusundaki günün tebligatlarını çeker, her birini
            PDF olarak kaydeder ve OCR işlemine gönderir. İşlem arka planda
            çalışır — tamamlandığında belgeler ilgili dosyanın belgeler
            listesinde görünür.
          </p>
          <button
            type="button"
            onClick={handlePull}
            disabled={pulling || !status?.token_configured}
            className="w-full rounded-2xl bg-accent py-2.5 font-medium text-cream hover:bg-accent/90 disabled:opacity-60"
          >
            {pulling ? "Çekiliyor..." : "Tebliğ çek"}
          </button>
          {pullResult && (
            <p className="mt-3 rounded-xl bg-green-50 p-3 text-sm text-green-700">
              {pullResult}
            </p>
          )}
          {error && (
            <p className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-danger">
              {error}
            </p>
          )}
        </section>
      </div>
    </AppShell>
  );
}
