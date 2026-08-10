import { Fragment } from "react";
import { DeadlineRow } from "../../components/DeadlineRow";
import { compareDeadlines, deadlineTagFor, formatDate } from "../../lib/status";
import { AnnuitiesSection } from "./AnnuitiesSection";
import { useFileDetail } from "./FileDetailContext";
import { useDeadlines } from "./useDeadlines";

export function DeadlinesSection() {
  const { fileId, file, setFile, loadFile } = useFileDetail();
  const {
    showDeadlineForm,
    setShowDeadlineForm,
    deadlineForm,
    setDeadlineForm,
    deadlineError,
    setDeadlineError,
    editingDeadlineId,
    setEditingDeadlineId,
    editForm,
    setEditForm,
    annuities,
    annuityError,
    payingYear,
    setPayingYear,
    payForm,
    setPayForm,
    handleCreateDeadline,
    startEditDeadline,
    handleUpdateDeadline,
    handleDeadlineStatus,
    handleAnnuityPay,
  } = useDeadlines(fileId, file, setFile, loadFile);

  return (
    <>
      <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-ink">Süreler</h2>
          {!showDeadlineForm && (
            <button
              type="button"
              onClick={() => setShowDeadlineForm(true)}
              className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5"
            >
              Süre ekle
            </button>
          )}
        </div>

        {/* Inline create form (spec 013). */}
        {showDeadlineForm && (
          <form
            onSubmit={handleCreateDeadline}
            className="mb-4 grid grid-cols-1 gap-3 rounded-[14px] border border-line bg-cream/40 p-3 sm:grid-cols-2"
          >
            <label className="block text-sm">
              <span className="mb-1 block text-muted">
                Süre türü<span className="text-danger"> *</span>
              </span>
              <input
                required
                value={deadlineForm.deadline_type}
                onChange={(e) =>
                  setDeadlineForm({
                    ...deadlineForm,
                    deadline_type: e.target.value,
                  })
                }
                className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
              />
            </label>
            <label className="block text-sm">
              <span className="mb-1 block text-muted">
                Son tarih<span className="text-danger"> *</span>
              </span>
              <input
                type="date"
                required
                value={deadlineForm.due_date}
                onChange={(e) =>
                  setDeadlineForm({
                    ...deadlineForm,
                    due_date: e.target.value,
                  })
                }
                className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
              />
            </label>
            <label className="block text-sm sm:col-span-2">
              <span className="mb-1 block text-muted">Açıklama</span>
              <input
                value={deadlineForm.description}
                onChange={(e) =>
                  setDeadlineForm({
                    ...deadlineForm,
                    description: e.target.value,
                  })
                }
                className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
              />
            </label>
            <div className="flex gap-2 sm:col-span-2">
              <button
                type="submit"
                className="rounded-[14px] bg-accent px-4 py-2 text-sm font-medium text-cream hover:bg-accent/90"
              >
                Ekle
              </button>
              <button
                type="button"
                onClick={() => {
                  setShowDeadlineForm(false);
                  setDeadlineForm({
                    deadline_type: "",
                    due_date: "",
                    description: "",
                  });
                  setDeadlineError(null);
                }}
                className="rounded-[14px] border border-line px-4 py-2 text-sm text-muted hover:text-ink"
              >
                İptal
              </button>
            </div>
          </form>
        )}

        {file!.deadlines.length === 0 && !showDeadlineForm ? (
          <p className="text-sm text-muted">Henüz süre yok.</p>
        ) : (
          <div className="space-y-2.5">
            {/* Most urgent first — an overdue deadline buried under settled
                ones is the failure this screen exists to catch. */}
            {[...file!.deadlines].sort(compareDeadlines).map((deadline) => {
              const tag = deadlineTagFor(deadline.status, deadline.due_date);
              const isEditing = editingDeadlineId === deadline.id;
              const isPending = deadline.status === "pending";
              return (
                <Fragment key={deadline.id}>
                  {isEditing ? (
                    <div className="grid grid-cols-1 gap-2 rounded-2xl border border-line bg-cream/40 p-3 sm:grid-cols-2">
                      <input
                        value={editForm.deadline_type}
                        onChange={(e) =>
                          setEditForm({
                            ...editForm,
                            deadline_type: e.target.value,
                          })
                        }
                        className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                      />
                      <input
                        type="date"
                        value={editForm.due_date}
                        onChange={(e) =>
                          setEditForm({
                            ...editForm,
                            due_date: e.target.value,
                          })
                        }
                        className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                      />
                      <input
                        value={editForm.description}
                        onChange={(e) =>
                          setEditForm({
                            ...editForm,
                            description: e.target.value,
                          })
                        }
                        placeholder="Açıklama"
                        className="w-full rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                      />
                      <select
                        value={editForm.status}
                        onChange={(e) =>
                          setEditForm({ ...editForm, status: e.target.value })
                        }
                        className="rounded-[14px] border border-line bg-card px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                      >
                        <option value="pending">Bekleyen</option>
                        <option value="completed">Tamamlanan</option>
                        <option value="cancelled">İptal edildi</option>
                      </select>
                      <div className="flex gap-2 sm:col-span-2">
                        <button
                          type="button"
                          onClick={() => handleUpdateDeadline(deadline.id)}
                          className="rounded-[14px] bg-accent px-3 py-1.5 text-xs font-medium text-cream hover:bg-accent/90"
                        >
                          Kaydet
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingDeadlineId(null)}
                          className="rounded-[14px] border border-line px-3 py-1.5 text-xs text-muted hover:text-ink"
                        >
                          İptal
                        </button>
                      </div>
                    </div>
                  ) : (
                    <DeadlineRow
                      title={deadline.deadline_type}
                      meta={[
                        `Son tarih: ${formatDate(deadline.due_date)}`,
                        deadline.description,
                        deadline.rule_id
                          ? `Kural: ${deadline.rule_id}${
                              deadline.basis_date
                                ? ` · Basis: ${formatDate(deadline.basis_date)}`
                                : ""
                            }${
                              deadline.offset_days != null
                                ? ` · +${deadline.offset_days} gün`
                                : ""
                            }`
                          : null,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                      statusLabel={tag.label}
                      statusVariant={tag.variant}
                      actions={
                        <div className="flex items-center gap-1.5">
                          {deadline.confidence === "low" && (
                            <span className="rounded-full bg-bronze/14 px-1.5 py-0.5 text-[11px] font-bold text-bronze">
                              Doğrulanmamış kural
                            </span>
                          )}
                          <button
                            type="button"
                            onClick={() => startEditDeadline(deadline)}
                            className="text-[11px] text-muted hover:text-ink"
                          >
                            Düzenle
                          </button>
                          {isPending && (
                            <>
                              <button
                                type="button"
                                onClick={() =>
                                  handleDeadlineStatus(deadline, "completed")
                                }
                                className="text-[11px] text-accent hover:underline"
                              >
                                Tamamla
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  handleDeadlineStatus(deadline, "cancelled")
                                }
                                className="text-[11px] text-danger hover:underline"
                              >
                                İptal et
                              </button>
                            </>
                          )}
                        </div>
                      }
                    />
                  )}
                </Fragment>
              );
            })}
          </div>
        )}
        {deadlineError && (
          <p className="mt-2 text-xs text-danger">{deadlineError}</p>
        )}
      </section>

      {/* Annuities / renewal fees (spec 030). Only shown for patents. */}
      <AnnuitiesSection
        ipType={file!.ip_type}
        annuities={annuities}
        annuityError={annuityError}
        payingYear={payingYear}
        setPayingYear={setPayingYear}
        payForm={payForm}
        setPayForm={setPayForm}
        handleAnnuityPay={handleAnnuityPay}
      />
    </>
  );
}
