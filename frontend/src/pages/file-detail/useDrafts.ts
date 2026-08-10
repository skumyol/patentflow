import { useCallback, useEffect, useState } from "react";
import { apiClient } from "../../lib/apiClient";
import type { DraftRecord, TemplateName } from "../../types";

const TEMPLATES: { name: TemplateName; label: string }[] = [
  { name: "itiraz", label: "İtiraz taslağı" },
  { name: "savunma", label: "Savunma taslağı" },
  { name: "email", label: "E-posta taslağı" },
];

export { TEMPLATES };

// Owns: drafts, draftError, pendingTemplate, editingDraftId, editText
// (spec 039). Exposes reloadDrafts and clearPendingTemplate for the parent's
// WebSocket handler (spec Q2).
export function useDrafts(fileId: string) {
  const [drafts, setDrafts] = useState<DraftRecord[]>([]);
  const [pendingTemplate, setPendingTemplate] = useState<TemplateName | null>(
    null,
  );
  const [draftError, setDraftError] = useState<string | null>(null);
  // Draft review (spec 016): per-draft editable text + review state.
  const [editingDraftId, setEditingDraftId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");

  const loadDrafts = useCallback(() => {
    if (!fileId) return;
    return apiClient
      .get<DraftRecord[]>(`/files/${fileId}/drafts`)
      .then(setDrafts);
  }, [fileId]);

  // Exposed for the parent's WebSocket handler (spec Q2).
  const reloadDrafts = useCallback(() => {
    if (!fileId) return Promise.resolve();
    return apiClient
      .get<DraftRecord[]>(`/files/${fileId}/drafts`)
      .then(setDrafts);
  }, [fileId]);

  const clearPendingTemplate = useCallback(() => {
    setPendingTemplate(null);
  }, []);

  useEffect(() => {
    loadDrafts();
  }, [loadDrafts]);

  async function handleGenerateDraft(templateName: TemplateName) {
    if (!fileId) return;
    setDraftError(null);
    setPendingTemplate(templateName);
    try {
      const draft = await apiClient.post<DraftRecord>(
        `/files/${fileId}/drafts`,
        {
          template_name: templateName,
          params: {},
        },
      );
      setDrafts((prev) => [draft, ...prev]);
    } catch {
      // Swallowing this left the button silently re-enabled with nothing to
      // show for the click.
      setDraftError("Taslak isteği gönderilemedi.");
      setPendingTemplate(null);
    }
  }

  async function copyDraft(text: string) {
    await navigator.clipboard.writeText(text);
  }

  // --- Draft review (spec 016) ---

  function startEditDraft(draft: DraftRecord) {
    setEditingDraftId(draft.id);
    setEditText(draft.output_text ?? "");
  }

  async function saveDraftEdit(draft: DraftRecord) {
    try {
      const updated = await apiClient.patch<DraftRecord>(
        `/drafts/${draft.id}`,
        { output_text: editText },
      );
      setDrafts((prev) => prev.map((d) => (d.id === draft.id ? updated : d)));
      setEditingDraftId(null);
    } catch {
      setDraftError("Taslak kaydedilemedi.");
    }
  }

  async function reviewDraft(
    draft: DraftRecord,
    nextStatus: "approved" | "rejected",
  ) {
    // If editing, send the edited text with the status so the approved text
    // is the edited version (atomic on the backend).
    const payload: { status: "approved" | "rejected"; output_text?: string } = {
      status: nextStatus,
    };
    if (editingDraftId === draft.id) {
      payload.output_text = editText;
    }
    try {
      const updated = await apiClient.patch<DraftRecord>(
        `/drafts/${draft.id}`,
        payload,
      );
      setDrafts((prev) => prev.map((d) => (d.id === draft.id ? updated : d)));
      setEditingDraftId(null);
    } catch {
      setDraftError(
        nextStatus === "approved"
          ? "Taslak onaylanamadı."
          : "Taslak reddedilemedi.",
      );
    }
  }

  return {
    drafts,
    draftError,
    pendingTemplate,
    editingDraftId,
    setEditingDraftId,
    editText,
    setEditText,
    handleGenerateDraft,
    reloadDrafts,
    clearPendingTemplate,
    copyDraft,
    startEditDraft,
    saveDraftEdit,
    reviewDraft,
  };
}
