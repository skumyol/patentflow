import { Link } from "react-router";
import { StatusTag } from "../../components/StatusTag";
import { formatDate } from "../../lib/status";
import { useFileDetail } from "./FileDetailContext";
import { useClaimComparison } from "./useClaimComparison";

export function ClaimComparisonSection({
  priorArtDocId,
  setPriorArtDocId,
}: {
  priorArtDocId: string;
  setPriorArtDocId: React.Dispatch<React.SetStateAction<string>>;
}) {
  const { fileId, file } = useFileDetail();
  const {
    claimComparisons,
    showClaimForm,
    setShowClaimForm,
    claimText,
    setClaimText,
    claimLabel,
    setClaimLabel,
    submittingClaim,
    claimError,
    handleCreateClaimComparison,
  } = useClaimComparison(fileId, priorArtDocId, setPriorArtDocId);

  return (
    <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-ink">İstem karşılaştırma</h2>
        <button
          type="button"
          onClick={() => setShowClaimForm(!showClaimForm)}
          aria-label={
            showClaimForm
              ? "İstem karşılaştırma formunu kapat"
              : "Yeni istem karşılaştırma"
          }
          className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
        >
          {showClaimForm ? "İptal" : "Yeni karşılaştırma"}
        </button>
      </div>

      {showClaimForm && (
        <div className="mb-4 space-y-3">
          <label className="block text-sm text-ink">
            <span className="mb-1 block text-xs text-muted">
              İstem etiketi (opsiyonel)
            </span>
            <input
              type="text"
              value={claimLabel}
              onChange={(e) => setClaimLabel(e.target.value)}
              placeholder="Örn. İstem 1"
              className="w-full rounded-xl border border-line bg-card p-2 text-sm text-ink focus:border-accent focus:outline-none"
            />
          </label>
          <label className="block text-sm text-ink">
            <span className="mb-1 block text-xs text-muted">İstem metni</span>
            <textarea
              value={claimText}
              onChange={(e) => setClaimText(e.target.value)}
              placeholder="İstem metnini buraya yapıştırın (en az 50 karakter)..."
              rows={5}
              className="w-full rounded-xl border border-line bg-card p-3 text-sm text-ink focus:border-accent focus:outline-none"
            />
            <span className="mt-1 block text-xs text-muted">
              {claimText.trim().length}/50 karakter
            </span>
          </label>
          <label className="block text-sm text-ink">
            <span className="mb-1 block text-xs text-muted">
              Önceki sanat belgesi
            </span>
            <select
              value={priorArtDocId}
              onChange={(e) => setPriorArtDocId(e.target.value)}
              className="w-full rounded-xl border border-line bg-card p-2 text-sm text-ink focus:border-accent focus:outline-none"
            >
              <option value="">Belge seçin...</option>
              {file!.documents.map((doc) => (
                <option key={doc.id} value={doc.id}>
                  {doc.original_filename}
                </option>
              ))}
            </select>
          </label>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={handleCreateClaimComparison}
              disabled={
                submittingClaim ||
                claimText.trim().length < 50 ||
                !priorArtDocId
              }
              aria-label="İstem karşılaştırması başlat"
              className="rounded-xl bg-accent px-4 py-2 text-sm text-white hover:bg-accent/90 disabled:opacity-60"
            >
              {submittingClaim ? "Gönderiliyor..." : "Karşılaştır"}
            </button>
          </div>
          {claimError && <p className="text-sm text-danger">{claimError}</p>}
        </div>
      )}

      {claimComparisons.length === 0 ? (
        <p className="text-sm text-muted">Henüz istem karşılaştırması yok.</p>
      ) : (
        <div className="space-y-2">
          {claimComparisons.map((c) => (
            <Link
              key={c.id}
              to={`/files/${fileId}/claim-comparison/${c.id}`}
              className="block rounded-xl border border-line p-3 hover:border-accent/40 hover:bg-accent/5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-sm text-ink">
                  {c.claim_label ?? "İstem"}
                </span>
                <StatusTag
                  variant={
                    c.status === "completed"
                      ? "green"
                      : c.status === "failed"
                        ? "red"
                        : "bronze"
                  }
                >
                  {c.status === "completed"
                    ? "Tamamlandı"
                    : c.status === "failed"
                      ? "Başarısız"
                      : "Bekliyor"}
                </StatusTag>
              </div>
              <div className="mt-1 flex items-center gap-3 text-xs text-muted">
                <span>{formatDate(c.created_at)}</span>
                {c.status === "completed" && (
                  <span>{c.element_count} eleman</span>
                )}
              </div>
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}
