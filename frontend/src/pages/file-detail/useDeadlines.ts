import { type SubmitEvent, useCallback, useEffect, useState } from "react";
import { apiClient } from "../../lib/apiClient";
import type { AnnuityRecord, DeadlineRecord, FileDetail } from "../../types";

// Owns: showDeadlineForm, deadlineForm, deadlineError, editingDeadlineId,
// editForm, annuities, annuityError, payingYear, payForm (spec 039).
export function useDeadlines(
  fileId: string,
  file: FileDetail | null,
  setFile: React.Dispatch<React.SetStateAction<FileDetail | null>>,
  loadFile: () => Promise<void> | undefined,
) {
  // Manual deadline create/edit (spec 013). The file detail page is
  // staff-only (ProtectedRoute defaults to staff; clients are redirected to
  // /portal), so these controls need no role gate here.
  const [showDeadlineForm, setShowDeadlineForm] = useState(false);
  const [deadlineForm, setDeadlineForm] = useState({
    deadline_type: "",
    due_date: "",
    description: "",
  });
  const [deadlineError, setDeadlineError] = useState<string | null>(null);
  const [editingDeadlineId, setEditingDeadlineId] = useState<string | null>(
    null,
  );
  const [editForm, setEditForm] = useState({
    deadline_type: "",
    due_date: "",
    description: "",
    status: "",
  });
  // Annuities (spec 030): patent renewal fee timeline + payment recording.
  const [annuities, setAnnuities] = useState<AnnuityRecord[]>([]);
  const [annuityError, setAnnuityError] = useState<string | null>(null);
  const [payingYear, setPayingYear] = useState<number | null>(null);
  const [payForm, setPayForm] = useState({
    paid_date: "",
    paid_amount: "",
    is_grace_period: false,
  });

  const loadAnnuities = useCallback(() => {
    if (!fileId) return;
    return apiClient
      .get<AnnuityRecord[]>(`/api/annuities/${fileId}`)
      .then(setAnnuities)
      .catch(() => {
        // 400 for non-patents is expected — silently skip.
        setAnnuities([]);
      });
  }, [fileId]);

  // Annuities are fetched after the file loads, so we only fetch for patents.
  useEffect(() => {
    if (file?.ip_type === "patent") {
      loadAnnuities();
    }
  }, [file?.ip_type, loadAnnuities]);

  async function handleCreateDeadline(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!fileId) return;
    setDeadlineError(null);
    try {
      const created = await apiClient.post<DeadlineRecord>(
        `/files/${fileId}/deadlines`,
        {
          deadline_type: deadlineForm.deadline_type,
          due_date: deadlineForm.due_date,
          description: deadlineForm.description || undefined,
        },
      );
      setFile((prev) =>
        prev ? { ...prev, deadlines: [...prev.deadlines, created] } : prev,
      );
      setDeadlineForm({ deadline_type: "", due_date: "", description: "" });
      setShowDeadlineForm(false);
    } catch {
      setDeadlineError("Süre eklenemedi.");
    }
  }

  function startEditDeadline(deadline: DeadlineRecord) {
    setEditingDeadlineId(deadline.id);
    setEditForm({
      deadline_type: deadline.deadline_type,
      due_date: deadline.due_date,
      description: deadline.description ?? "",
      status: deadline.status,
    });
  }

  async function handleUpdateDeadline(deadlineId: string) {
    setDeadlineError(null);
    try {
      const updated = await apiClient.patch<DeadlineRecord>(
        `/deadlines/${deadlineId}`,
        {
          deadline_type: editForm.deadline_type,
          due_date: editForm.due_date,
          description: editForm.description || undefined,
          status: editForm.status,
        },
      );
      setFile((prev) =>
        prev
          ? {
              ...prev,
              deadlines: prev.deadlines.map((d) =>
                d.id === deadlineId ? updated : d,
              ),
            }
          : prev,
      );
      setEditingDeadlineId(null);
    } catch {
      setDeadlineError("Süre güncellenemedi.");
    }
  }

  async function handleDeadlineStatus(
    deadline: DeadlineRecord,
    nextStatus: "completed" | "cancelled" | "pending",
  ) {
    // Optimistic update, rollback on error — same pattern as the client
    // assign select. A stuck "Tamamlandı" tag that the server rejected is
    // worse than a brief flash back.
    setFile((prev) =>
      prev
        ? {
            ...prev,
            deadlines: prev.deadlines.map((d) =>
              d.id === deadline.id ? { ...d, status: nextStatus } : d,
            ),
          }
        : prev,
    );
    try {
      const updated = await apiClient.patch<DeadlineRecord>(
        `/deadlines/${deadline.id}`,
        { status: nextStatus },
      );
      setFile((prev) =>
        prev
          ? {
              ...prev,
              deadlines: prev.deadlines.map((d) =>
                d.id === deadline.id ? updated : d,
              ),
            }
          : prev,
      );
    } catch {
      // Roll back to the pre-patch state by reloading.
      loadFile();
      setDeadlineError("Süre durumu güncellenemedi.");
    }
  }

  async function handleAnnuityPay(annuityYear: number) {
    if (!fileId || !payForm.paid_date || !payForm.paid_amount) return;
    setAnnuityError(null);
    try {
      await apiClient.post(`/api/annuities/${fileId}/${annuityYear}/pay`, {
        paid_date: payForm.paid_date,
        paid_amount: Number.parseFloat(payForm.paid_amount),
        is_grace_period: payForm.is_grace_period,
      });
      setPayingYear(null);
      setPayForm({ paid_date: "", paid_amount: "", is_grace_period: false });
      loadAnnuities();
    } catch {
      setAnnuityError("Ödeme kaydedilemedi.");
    }
  }

  return {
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
  };
}
