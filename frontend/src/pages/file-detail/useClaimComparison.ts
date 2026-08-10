import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { apiClient } from "../../lib/apiClient";
import type { ClaimComparisonSummary } from "../../types";

// Owns: claimComparisons, showClaimForm, claimText, claimLabel,
// submittingClaim, claimError (spec 039).
// priorArtDocId is lifted to the parent per spec Q1 — passed as prop.
export function useClaimComparison(
  fileId: string,
  priorArtDocId: string,
  setPriorArtDocId: React.Dispatch<React.SetStateAction<string>>,
) {
  const navigate = useNavigate();
  // Claim comparison (spec 035): LLM-based element-by-element comparison.
  const [claimComparisons, setClaimComparisons] = useState<
    ClaimComparisonSummary[]
  >([]);
  const [showClaimForm, setShowClaimForm] = useState(false);
  const [claimText, setClaimText] = useState("");
  const [claimLabel, setClaimLabel] = useState("");
  const [submittingClaim, setSubmittingClaim] = useState(false);
  const [claimError, setClaimError] = useState<string | null>(null);

  const loadClaimComparisons = useCallback(() => {
    if (!fileId) return;
    return apiClient
      .get<ClaimComparisonSummary[]>(`/api/files/${fileId}/claim-comparisons`)
      .then(setClaimComparisons)
      .catch(() => setClaimComparisons([]));
  }, [fileId]);

  useEffect(() => {
    loadClaimComparisons();
  }, [loadClaimComparisons]);

  async function handleCreateClaimComparison() {
    if (!fileId || claimText.trim().length < 50 || !priorArtDocId) return;
    setSubmittingClaim(true);
    setClaimError(null);
    try {
      const result = await apiClient.post<{
        id: string;
      }>(`/api/files/${fileId}/claim-comparisons`, {
        claim_text: claimText,
        claim_label: claimLabel || null,
        prior_art_document_id: priorArtDocId,
      });
      setShowClaimForm(false);
      setClaimText("");
      setClaimLabel("");
      setPriorArtDocId("");
      loadClaimComparisons();
      // Navigate to the comparison page
      navigate(`/files/${fileId}/claim-comparison/${result.id}`);
    } catch {
      setClaimError(
        "Karşılaştırma oluşturulamadı. İstem metni en az 50 karakter olmalı.",
      );
    } finally {
      setSubmittingClaim(false);
    }
  }

  return {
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
  };
}
