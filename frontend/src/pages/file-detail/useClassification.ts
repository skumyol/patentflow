import { useCallback, useEffect, useState } from "react";
import { apiClient } from "../../lib/apiClient";
import type { ClassificationSuggestion, FileClassification } from "../../types";

// Owns: classification, suggestions, classificationError, showClassForm,
// classLoading, classForm (spec 039).
export function useClassification(fileId: string) {
  // Classification suggestions (spec 034): CPC/IPC code suggestion + review.
  const [classification, setClassification] = useState<FileClassification>({
    ipc_classes: [],
    cpc_classes: [],
  });
  const [suggestions, setSuggestions] = useState<ClassificationSuggestion[]>(
    [],
  );
  const [classificationError, setClassificationError] = useState<string | null>(
    null,
  );
  const [showClassForm, setShowClassForm] = useState(false);
  const [classLoading, setClassLoading] = useState(false);
  const [classForm, setClassForm] = useState({
    text_source: "file" as "file" | "document" | "override",
    text_override: "",
    keep_rejected: true,
  });

  const loadClassification = useCallback(() => {
    if (!fileId) return;
    Promise.all([
      apiClient.get<FileClassification>(`/api/files/${fileId}/classification`),
      apiClient.get<ClassificationSuggestion[]>(
        `/api/files/${fileId}/classification/suggestions`,
      ),
    ])
      .then(([cls, sugg]) => {
        setClassification(cls);
        setSuggestions(sugg);
      })
      .catch(() => {
        setClassification({ ipc_classes: [], cpc_classes: [] });
        setSuggestions([]);
      });
  }, [fileId]);

  useEffect(() => {
    loadClassification();
  }, [loadClassification]);

  async function handleSuggestClassification() {
    if (!fileId) return;
    setClassLoading(true);
    setClassificationError(null);
    try {
      await apiClient.post(`/api/files/${fileId}/classification/suggest`, {
        scheme: "both",
        text_source: classForm.text_source,
        text_override:
          classForm.text_source === "override" ? classForm.text_override : null,
        keep_rejected: classForm.keep_rejected,
      });
      setShowClassForm(false);
      // Poll for suggestions to appear
      setTimeout(() => loadClassification(), 2000);
    } catch {
      setClassificationError(
        "Öneri alınamadı. OpenRouter API anahtarı gerekli olabilir.",
      );
    } finally {
      setClassLoading(false);
    }
  }

  async function handleReviewSuggestion(
    suggestionId: string,
    newStatus: "accepted" | "rejected",
  ) {
    setClassificationError(null);
    try {
      await apiClient.patch(`/api/classification-suggestions/${suggestionId}`, {
        status: newStatus,
      });
      loadClassification();
    } catch {
      setClassificationError("Öneri güncellenemedi.");
    }
  }

  return {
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
  };
}
