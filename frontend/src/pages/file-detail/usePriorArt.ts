import { useCallback, useEffect, useState } from "react";
import { apiClient } from "../../lib/apiClient";
import type { PriorArtSearchSummary } from "../../types";

// Owns: priorArtSearches, priorArtError, showPriorArtForm, priorArtQuery,
// submittingPriorArt (spec 039).
export function usePriorArt(fileId: string) {
  // Prior-art searches (spec 033): semantic search against TR patent corpus.
  const [priorArtSearches, setPriorArtSearches] = useState<
    PriorArtSearchSummary[]
  >([]);
  const [priorArtError, setPriorArtError] = useState<string | null>(null);
  const [showPriorArtForm, setShowPriorArtForm] = useState(false);
  const [priorArtQuery, setPriorArtQuery] = useState("");
  const [submittingPriorArt, setSubmittingPriorArt] = useState(false);

  const loadPriorArtSearches = useCallback(() => {
    if (!fileId) return;
    return apiClient
      .get<PriorArtSearchSummary[]>(`/api/prior-art/searches?file_id=${fileId}`)
      .then(setPriorArtSearches)
      .catch(() => setPriorArtSearches([]));
  }, [fileId]);

  useEffect(() => {
    loadPriorArtSearches();
  }, [loadPriorArtSearches]);

  async function handleCreatePriorArtSearch() {
    if (!fileId || priorArtQuery.trim().length < 50) return;
    setSubmittingPriorArt(true);
    setPriorArtError(null);
    try {
      await apiClient.post("/api/prior-art/searches", {
        query_text: priorArtQuery,
        file_id: fileId,
      });
      setShowPriorArtForm(false);
      setPriorArtQuery("");
      loadPriorArtSearches();
    } catch {
      setPriorArtError("Arama oluşturulamadı. Metin en az 50 karakter olmalı.");
    } finally {
      setSubmittingPriorArt(false);
    }
  }

  return {
    priorArtSearches,
    priorArtError,
    showPriorArtForm,
    setShowPriorArtForm,
    priorArtQuery,
    setPriorArtQuery,
    submittingPriorArt,
    handleCreatePriorArtSearch,
  };
}
