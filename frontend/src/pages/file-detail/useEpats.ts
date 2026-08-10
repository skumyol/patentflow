import { useCallback, useEffect, useState } from "react";
import { apiClient } from "../../lib/apiClient";
import type { EpatsChecklist } from "../../types";

/** EPATS action types (spec 031). Labels match the backend templates. */
const EPATS_ACTION_TYPES: { value: string; label: string }[] = [
  { value: "search_request", label: "Araştırma raporu talebi" },
  { value: "examination_request", label: "İnceleme talebi" },
  { value: "annuity_payment", label: "Yıllık ücret ödemesi" },
  { value: "response_to_oa", label: "Office action cevabı" },
  { value: "divisional", label: "Bölünmüş başvuru" },
  { value: "pct_national_phase", label: "PCT ulusal faz" },
];

export { EPATS_ACTION_TYPES };

// Owns: checklists, checklistError, showChecklistForm, newChecklist,
// filingChecklistId, fileForm (spec 039).
export function useEpats(fileId: string) {
  // EPATS checklists (spec 031): preparation/tracking only.
  const [checklists, setChecklists] = useState<EpatsChecklist[]>([]);
  const [checklistError, setChecklistError] = useState<string | null>(null);
  const [showChecklistForm, setShowChecklistForm] = useState(false);
  const [newChecklist, setNewChecklist] = useState({
    action_type: "search_request",
    title: "",
  });
  const [filingChecklistId, setFilingChecklistId] = useState<string | null>(
    null,
  );
  const [fileForm, setFileForm] = useState({ filed_date: "" });

  const loadChecklists = useCallback(() => {
    if (!fileId) return;
    return apiClient
      .get<EpatsChecklist[]>(`/api/epats-checklists?file_id=${fileId}`)
      .then(setChecklists)
      .catch(() => setChecklists([]));
  }, [fileId]);

  useEffect(() => {
    loadChecklists();
  }, [loadChecklists]);

  async function handleCreateChecklist(e: React.FormEvent) {
    e.preventDefault();
    if (!fileId || !newChecklist.title) return;
    setChecklistError(null);
    try {
      await apiClient.post("/api/epats-checklists", {
        file_id: fileId,
        action_type: newChecklist.action_type,
        title: newChecklist.title,
      });
      setShowChecklistForm(false);
      setNewChecklist({ action_type: "search_request", title: "" });
      loadChecklists();
    } catch {
      setChecklistError("İşlem listesi oluşturulamadı.");
    }
  }

  async function handleToggleItem(
    checklistId: string,
    itemId: string,
    checked: boolean,
  ) {
    try {
      await apiClient.patch(
        `/api/epats-checklists/${checklistId}/items/${itemId}`,
        { is_checked: checked },
      );
      loadChecklists();
    } catch {
      setChecklistError("Öğe güncellenemedi.");
    }
  }

  async function handleRecordFiling(checklistId: string) {
    if (!fileForm.filed_date) return;
    setChecklistError(null);
    try {
      await apiClient.post(`/api/epats-checklists/${checklistId}/file`, {
        filed_date: fileForm.filed_date,
      });
      setFilingChecklistId(null);
      setFileForm({ filed_date: "" });
      loadChecklists();
    } catch {
      setChecklistError("İşlem kaydedilemedi.");
    }
  }

  async function handleCancelChecklist(checklistId: string) {
    setChecklistError(null);
    try {
      await apiClient.delete(`/api/epats-checklists/${checklistId}`);
      loadChecklists();
    } catch {
      setChecklistError("İşlem iptal edilemedi.");
    }
  }

  return {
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
  };
}
