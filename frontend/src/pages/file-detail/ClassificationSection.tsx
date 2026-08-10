import { useFileDetail } from "./FileDetailContext";
import { useClassification } from "./useClassification";

export function ClassificationSection() {
  const { fileId } = useFileDetail();
  const {
    classification,
    suggestions,
    classificationError,
    showClassForm,
    setShowClassForm,
    classLoading,
    classForm,
    setClassForm,
    handleSuggestClassification,
    handleReviewSuggestion,
  } = useClassification(fileId);

  return (
    <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-ink">Sınıflandırma</h2>
        <button
          type="button"
          onClick={() => setShowClassForm((v) => !v)}
          aria-label={
            showClassForm
              ? "Sınıflandırma formunu kapat"
              : "Sınıflandırma önerisi al"
          }
          className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
        >
          {showClassForm ? "Vazgeç" : "Öneri al"}
        </button>
      </div>

      {/* Accepted codes */}
      <div className="mb-3 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-muted">IPC:</span>
          {classification.ipc_classes.length === 0 ? (
            <span className="text-xs text-muted">—</span>
          ) : (
            classification.ipc_classes.map((c) => (
              <span
                key={c}
                className="rounded-lg bg-accent/10 px-2 py-0.5 text-xs text-accent"
              >
                {c}
              </span>
            ))
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-muted">CPC:</span>
          {classification.cpc_classes.length === 0 ? (
            <span className="text-xs text-muted">—</span>
          ) : (
            classification.cpc_classes.map((c) => (
              <span
                key={c}
                className="rounded-lg bg-accent/10 px-2 py-0.5 text-xs text-accent"
              >
                {c}
              </span>
            ))
          )}
        </div>
      </div>

      {classificationError && (
        <p className="mb-3 text-sm text-danger">{classificationError}</p>
      )}

      {showClassForm && (
        <div className="mb-4 space-y-2 rounded-[14px] border border-line bg-base p-3">
          <label className="block text-sm text-ink">
            Metin kaynağı
            <select
              value={classForm.text_source}
              onChange={(e) =>
                setClassForm((p) => ({
                  ...p,
                  text_source: e.target.value as
                    | "file"
                    | "document"
                    | "override",
                }))
              }
              className="mt-1 w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm"
            >
              <option value="file">Dosya başlığı + özet</option>
              <option value="document">Yüklenen belge</option>
              <option value="override">Manuel metin</option>
            </select>
          </label>
          {classForm.text_source === "override" && (
            <label className="block text-sm text-ink">
              Buluş metni
              <textarea
                value={classForm.text_override}
                onChange={(e) =>
                  setClassForm((p) => ({
                    ...p,
                    text_override: e.target.value,
                  }))
                }
                rows={4}
                placeholder="Buluş açıklamasını buraya yapıştırın..."
                className="mt-1 w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm"
              />
            </label>
          )}
          <label className="flex items-center gap-2 text-sm text-ink">
            <input
              type="checkbox"
              checked={classForm.keep_rejected}
              onChange={(e) =>
                setClassForm((p) => ({
                  ...p,
                  keep_rejected: e.target.checked,
                }))
              }
            />
            Reddedilen önerileri koru
          </label>
          <button
            type="button"
            onClick={handleSuggestClassification}
            disabled={classLoading}
            aria-label="Sınıflandırma önerisi iste"
            className="rounded-[14px] bg-accent px-4 py-2 text-sm text-white disabled:opacity-50"
          >
            {classLoading ? "Gönderiliyor..." : "Öner"}
          </button>
        </div>
      )}

      {/* Suggestion list */}
      {suggestions.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-sm font-medium text-ink">Öneriler</h3>
          {suggestions.map((s) => (
            <div
              key={s.id}
              className={`rounded-[14px] border p-3 ${
                s.status === "rejected"
                  ? "border-line bg-base opacity-60"
                  : "border-line bg-base"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-sm font-medium text-ink">
                      {s.code}
                    </span>
                    <span
                      className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                        s.confidence === "high"
                          ? "bg-green-100 text-green-700"
                          : s.confidence === "medium"
                            ? "bg-amber-100 text-amber-700"
                            : "bg-red-100 text-red-700"
                      }`}
                      title="Bu güven skoru LLM'nin kendi değerlendirmesidir, kalibre edilmiş bir olasılık değildir."
                    >
                      {s.confidence === "high"
                        ? "yüksek"
                        : s.confidence === "medium"
                          ? "orta"
                          : "düşük"}
                    </span>
                    <span className="text-[10px] uppercase text-muted">
                      {s.scheme}
                    </span>
                    {s.status !== "pending" && (
                      <span className="text-[10px] text-muted">
                        {s.status === "accepted"
                          ? "kabul edildi"
                          : "reddedildi"}
                      </span>
                    )}
                  </div>
                  {s.code_title && (
                    <p className="mt-0.5 text-xs text-muted">{s.code_title}</p>
                  )}
                  {s.reasoning && (
                    <p className="mt-1 text-xs text-ink">{s.reasoning}</p>
                  )}
                </div>
                {s.status === "pending" && (
                  <div className="flex gap-1">
                    <button
                      type="button"
                      onClick={() => handleReviewSuggestion(s.id, "accepted")}
                      aria-label="Öneriyi kabul et"
                      className="rounded-lg bg-green-600 px-2 py-1 text-xs text-white hover:bg-green-700"
                    >
                      Kabul
                    </button>
                    <button
                      type="button"
                      onClick={() => handleReviewSuggestion(s.id, "rejected")}
                      aria-label="Öneriyi reddet"
                      className="rounded-lg border border-line px-2 py-1 text-xs text-muted hover:bg-base"
                    >
                      Reddet
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
