import { StatusTag } from "../../components/StatusTag";
import { formatDate } from "../../lib/status";
import { useFileDetail } from "./FileDetailContext";
import { EPATS_ACTION_TYPES, useEpats } from "./useEpats";

export function EpatsSection() {
  const { fileId } = useFileDetail();
  const {
    checklists,
    checklistError,
    showChecklistForm,
    setShowChecklistForm,
    newChecklist,
    setNewChecklist,
    filingChecklistId,
    setFilingChecklistId,
    fileForm,
    setFileForm,
    handleCreateChecklist,
    handleToggleItem,
    handleRecordFiling,
    handleCancelChecklist,
  } = useEpats(fileId);

  return (
    <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-ink">EPATS işlemleri</h2>
        <button
          type="button"
          onClick={() => setShowChecklistForm((v) => !v)}
          aria-label={
            showChecklistForm ? "İşlem formunu kapat" : "Yeni EPATS işlemi ekle"
          }
          className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
        >
          {showChecklistForm ? "Vazgeç" : "Yeni işlem"}
        </button>
      </div>
      <p className="mb-3 text-xs text-muted">
        PatentFlow EPATS'ta işlem yapmaz — bu liste hazırlık ve takip içindir.
        İşlemi EPATS'ta manuel tamamladıktan sonra "Tamamlandı" ile onaylayın.
      </p>
      {checklistError && (
        <p className="mb-3 text-sm text-danger">{checklistError}</p>
      )}
      {showChecklistForm && (
        <form
          onSubmit={handleCreateChecklist}
          className="mb-4 space-y-2 rounded-[14px] border border-line bg-base p-3"
        >
          <label className="block text-sm text-ink">
            İşlem türü
            <select
              value={newChecklist.action_type}
              onChange={(e) =>
                setNewChecklist((p) => ({
                  ...p,
                  action_type: e.target.value,
                }))
              }
              className="mt-1 w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm"
            >
              {EPATS_ACTION_TYPES.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm text-ink">
            Başlık
            <input
              value={newChecklist.title}
              onChange={(e) =>
                setNewChecklist((p) => ({ ...p, title: e.target.value }))
              }
              placeholder="Örn. Araştırma raporu talebi"
              className="mt-1 w-full rounded-[10px] border border-line bg-card px-3 py-2 text-sm"
            />
          </label>
          <button
            type="submit"
            disabled={!newChecklist.title}
            className="rounded-[14px] bg-accent px-4 py-2 text-sm text-white disabled:opacity-50"
          >
            Oluştur
          </button>
        </form>
      )}
      {checklists.length === 0 ? (
        <p className="text-sm text-muted">Henüz EPATS işlemi yok.</p>
      ) : (
        <div className="space-y-3">
          {checklists.map((cl) => {
            const actionLabel =
              EPATS_ACTION_TYPES.find((t) => t.value === cl.action_type)
                ?.label ?? cl.action_type;
            const allChecked =
              cl.items.length > 0 && cl.items.every((i) => i.is_checked);
            return (
              <div
                key={cl.id}
                className="rounded-[14px] border border-line bg-base p-3"
              >
                <div className="mb-2 flex items-center justify-between">
                  <div>
                    <span className="text-sm font-medium text-ink">
                      {cl.title}
                    </span>
                    <span className="ml-2 text-xs text-muted">
                      {actionLabel}
                    </span>
                  </div>
                  <StatusTag
                    variant={
                      cl.status === "filed"
                        ? "green"
                        : cl.status === "cancelled"
                          ? "neutral"
                          : "bronze"
                    }
                  >
                    {cl.status === "filed"
                      ? "Tamamlandı"
                      : cl.status === "cancelled"
                        ? "İptal"
                        : "Hazırlanıyor"}
                  </StatusTag>
                </div>
                {cl.status === "filed" && cl.filed_date && (
                  <p className="mb-2 text-xs text-muted">
                    Tamamlandı: {formatDate(cl.filed_date)}
                  </p>
                )}
                {cl.status === "preparing" && (
                  <ul className="space-y-1">
                    {cl.items.map((item) => (
                      <li key={item.id} className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={item.is_checked}
                          onChange={(e) =>
                            handleToggleItem(cl.id, item.id, e.target.checked)
                          }
                          className="h-4 w-4 rounded border-line"
                        />
                        <span
                          className={`text-sm ${item.is_checked ? "text-muted line-through" : "text-ink"}`}
                        >
                          {item.label}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
                {cl.status === "preparing" && (
                  <div className="mt-3 flex gap-2">
                    {filingChecklistId === cl.id ? (
                      <div className="flex items-center gap-2">
                        <input
                          type="date"
                          value={fileForm.filed_date}
                          onChange={(e) =>
                            setFileForm({ filed_date: e.target.value })
                          }
                          className="rounded-[10px] border border-line bg-card px-2 py-1 text-sm"
                        />
                        <button
                          type="button"
                          onClick={() => handleRecordFiling(cl.id)}
                          disabled={!fileForm.filed_date}
                          className="rounded-[14px] bg-accent px-3 py-1.5 text-sm text-white disabled:opacity-50"
                        >
                          Onayla
                        </button>
                        <button
                          type="button"
                          onClick={() => setFilingChecklistId(null)}
                          className="rounded-[14px] border border-line px-3 py-1.5 text-sm text-muted"
                        >
                          Vazgeç
                        </button>
                      </div>
                    ) : (
                      <>
                        <button
                          type="button"
                          onClick={() => setFilingChecklistId(cl.id)}
                          disabled={!allChecked}
                          className="rounded-[14px] bg-accent px-3 py-1.5 text-sm text-white disabled:opacity-50"
                          title={
                            allChecked
                              ? "İşlemi EPATS'ta tamamladığınızı onaylayın"
                              : "Tüm öğeleri işaretleyin"
                          }
                        >
                          Tamamlandı
                        </button>
                        <button
                          type="button"
                          onClick={() => handleCancelChecklist(cl.id)}
                          className="rounded-[14px] border border-line px-3 py-1.5 text-sm text-muted"
                        >
                          İptal
                        </button>
                      </>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
