import { Link } from "react-router";
import { StatusTag } from "../../components/StatusTag";
import { formatDate } from "../../lib/status";
import { useFileDetail } from "./FileDetailContext";
import { usePriorArt } from "./usePriorArt";

export function PriorArtSection() {
  const { fileId } = useFileDetail();
  const {
    priorArtSearches,
    priorArtError,
    showPriorArtForm,
    setShowPriorArtForm,
    priorArtQuery,
    setPriorArtQuery,
    submittingPriorArt,
    handleCreatePriorArtSearch,
  } = usePriorArt(fileId);

  return (
    <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-ink">
          Önceki teknik araştırması
        </h2>
        <button
          type="button"
          onClick={() => setShowPriorArtForm(!showPriorArtForm)}
          className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
        >
          {showPriorArtForm ? "İptal" : "Yeni araştırma"}
        </button>
      </div>

      {showPriorArtForm && (
        <div className="mb-4 space-y-3">
          <textarea
            value={priorArtQuery}
            onChange={(e) => setPriorArtQuery(e.target.value)}
            placeholder="Buluş açıklamasını buraya yapıştırın (en az 50 karakter)..."
            rows={5}
            className="w-full rounded-xl border border-line bg-card p-3 text-sm text-ink focus:border-accent focus:outline-none"
          />
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={handleCreatePriorArtSearch}
              disabled={submittingPriorArt || priorArtQuery.trim().length < 50}
              className="rounded-xl bg-accent px-4 py-2 text-sm text-white hover:bg-accent/90 disabled:opacity-60"
            >
              {submittingPriorArt ? "Gönderiliyor..." : "Ara"}
            </button>
            <span className="text-xs text-muted">
              {priorArtQuery.trim().length}/50 karakter
            </span>
          </div>
          {priorArtError && (
            <p className="text-sm text-danger">{priorArtError}</p>
          )}
        </div>
      )}

      {priorArtSearches.length === 0 ? (
        <p className="text-sm text-muted">Henüz önceki teknik araması yok.</p>
      ) : (
        <div className="space-y-2">
          {priorArtSearches.map((s) => (
            <Link
              key={s.id}
              to={`/prior-art/${s.id}`}
              className="block rounded-xl border border-line p-3 hover:border-accent/40 hover:bg-accent/5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-sm text-ink">
                  {s.query_text.slice(0, 80)}
                  {s.query_text.length > 80 ? "..." : ""}
                </span>
                <StatusTag
                  variant={
                    s.status === "completed"
                      ? "green"
                      : s.status === "failed"
                        ? "red"
                        : "bronze"
                  }
                >
                  {s.status === "completed"
                    ? "Tamamlandı"
                    : s.status === "failed"
                      ? "Başarısız"
                      : "Bekliyor"}
                </StatusTag>
              </div>
              <div className="mt-1 flex items-center gap-3 text-xs text-muted">
                <span>{formatDate(s.created_at)}</span>
                {s.status === "completed" && (
                  <span>{s.result_count} sonuç</span>
                )}
                {s.novelty_risk && (
                  <span
                    className={
                      s.novelty_risk === "high"
                        ? "text-danger"
                        : s.novelty_risk === "moderate"
                          ? "text-amber-600"
                          : "text-green-600"
                    }
                  >
                    {s.novelty_risk === "high"
                      ? "Yüksek risk"
                      : s.novelty_risk === "moderate"
                        ? "Orta risk"
                        : "Düşük risk"}
                  </span>
                )}
              </div>
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}
