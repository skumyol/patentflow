import { AIBox } from "../../components/AIBox";
import { StatusTag } from "../../components/StatusTag";
import { draftTagFor } from "../../lib/status";
import type { useDrafts } from "./useDrafts";
import { TEMPLATES } from "./useDrafts";

export function DraftsSection({
  draftsHook,
}: {
  draftsHook: ReturnType<typeof useDrafts>;
}) {
  const {
    drafts,
    draftError,
    pendingTemplate,
    editingDraftId,
    setEditingDraftId,
    editText,
    setEditText,
    handleGenerateDraft,
    copyDraft,
    startEditDraft,
    saveDraftEdit,
    reviewDraft,
  } = draftsHook;

  return (
    <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
      <h2 className="mb-4 text-lg font-semibold text-ink">Taslaklar</h2>
      <div className="mb-4 flex flex-wrap gap-2">
        {TEMPLATES.map((tpl) => (
          <button
            key={tpl.name}
            type="button"
            onClick={() => handleGenerateDraft(tpl.name)}
            disabled={pendingTemplate === tpl.name}
            className="rounded-[14px] border border-accent/40 px-3 py-1.5 text-sm text-accent hover:bg-accent/5 disabled:opacity-60"
          >
            {pendingTemplate === tpl.name ? "Oluşturuluyor..." : tpl.label}
          </button>
        ))}
      </div>
      {draftError && <p className="mb-3 text-sm text-danger">{draftError}</p>}
      {drafts.length === 0 ? (
        <p className="text-sm text-muted">Henüz taslak yok.</p>
      ) : (
        <div className="space-y-3">
          {drafts.map((draft) => {
            const label =
              TEMPLATES.find((t) => t.name === draft.template_name)?.label ??
              draft.template_name;
            const failed = draft.status === "failed";
            const isReady = draft.status === "ready";
            const isReviewed =
              draft.status === "approved" || draft.status === "rejected";
            const isEditing = editingDraftId === draft.id;
            return (
              <AIBox key={draft.id} label={label}>
                <div className="mb-2">
                  <StatusTag variant={draftTagFor(draft.status).variant}>
                    {draftTagFor(draft.status).label}
                  </StatusTag>
                </div>
                {/* A failed draft has no output_text, so rendering on
                    output_text alone left it on "Bekleniyor..." forever —
                    branch on status, not on the text being present. */}
                {failed ? (
                  <div>
                    <p className="text-sm text-cream/70">
                      Taslak oluşturulamadı.
                      {draft.output_text ? ` ${draft.output_text}` : ""}
                    </p>
                    <button
                      type="button"
                      onClick={() => handleGenerateDraft(draft.template_name)}
                      className="mt-2 rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                    >
                      Tekrar dene
                    </button>
                  </div>
                ) : isReady && isEditing ? (
                  /* Edit mode (spec 016): textarea + save/approve/reject. */
                  <>
                    <textarea
                      value={editText}
                      onChange={(e) => setEditText(e.target.value)}
                      rows={10}
                      className="max-h-64 w-full overflow-y-auto whitespace-pre-wrap rounded-xl border border-cream/20 bg-cream/5 p-3 text-sm text-cream/90 focus:border-cream/40 focus:outline-none"
                    />
                    <div className="mt-2 flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => saveDraftEdit(draft)}
                        className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                      >
                        Kaydet
                      </button>
                      <button
                        type="button"
                        onClick={() => reviewDraft(draft, "approved")}
                        className="rounded-xl bg-green-600/80 px-3 py-1 text-xs text-white hover:bg-green-600"
                      >
                        Onayla
                      </button>
                      <button
                        type="button"
                        onClick={() => reviewDraft(draft, "rejected")}
                        className="rounded-xl border border-red-400/40 px-3 py-1 text-xs text-red-300 hover:bg-red-400/10"
                      >
                        Reddet
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingDraftId(null)}
                        className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/60 hover:bg-cream/10"
                      >
                        İptal
                      </button>
                    </div>
                  </>
                ) : isReady && draft.output_text ? (
                  /* Ready, not editing: read-only text + edit/approve/reject. */
                  <>
                    <pre className="max-h-64 overflow-y-auto whitespace-pre-wrap text-sm text-cream/82">
                      {draft.output_text}
                    </pre>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => copyDraft(draft.output_text ?? "")}
                        className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                      >
                        Kopyala
                      </button>
                      <button
                        type="button"
                        onClick={() => startEditDraft(draft)}
                        className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                      >
                        Düzenle
                      </button>
                      <button
                        type="button"
                        onClick={() => reviewDraft(draft, "approved")}
                        className="rounded-xl bg-green-600/80 px-3 py-1 text-xs text-white hover:bg-green-600"
                      >
                        Onayla
                      </button>
                      <button
                        type="button"
                        onClick={() => reviewDraft(draft, "rejected")}
                        className="rounded-xl border border-red-400/40 px-3 py-1 text-xs text-red-300 hover:bg-red-400/10"
                      >
                        Reddet
                      </button>
                    </div>
                  </>
                ) : isReviewed ? (
                  /* Approved/rejected: read-only text + copy. A rejected
                     draft can be re-generated from scratch. */
                  <>
                    <pre className="max-h-64 overflow-y-auto whitespace-pre-wrap text-sm text-cream/82">
                      {draft.output_text ?? "—"}
                    </pre>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => copyDraft(draft.output_text ?? "")}
                        className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                      >
                        Kopyala
                      </button>
                      {draft.status === "rejected" && (
                        <button
                          type="button"
                          onClick={() =>
                            handleGenerateDraft(draft.template_name)
                          }
                          className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                        >
                          Tekrar dene
                        </button>
                      )}
                      {draft.status === "approved" && (
                        <button
                          type="button"
                          onClick={() => startEditDraft(draft)}
                          className="rounded-xl border border-cream/20 px-3 py-1 text-xs text-cream/80 hover:bg-cream/10"
                        >
                          Düzenle
                        </button>
                      )}
                    </div>
                  </>
                ) : (
                  <p className="text-xs text-cream/60">Bekleniyor...</p>
                )}
              </AIBox>
            );
          })}
        </div>
      )}
    </section>
  );
}
