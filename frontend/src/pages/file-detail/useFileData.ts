import { useCallback, useEffect, useState } from "react";
import { apiClient } from "../../lib/apiClient";
import type { ClientAccount, FileDetail } from "../../types";

// Owns: file, loading, clients, assignError (spec 039).
// Handles the initial file load + clients load. Also exposes refreshFile
// (for WebSocket-driven reloads) and patchDocumentStatus (for the
// document_processed WebSocket handler).
export function useFileData(fileId: string) {
  const [file, setFile] = useState<FileDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [clients, setClients] = useState<ClientAccount[]>([]);
  const [assignError, setAssignError] = useState<string | null>(null);
  // priorArtDocId is the one cross-section dependency (spec Q1): set in the
  // prior-art document selector, read by claim comparison. Lifted to the
  // parent's data hook so the parent component itself has zero useState.
  const [priorArtDocId, setPriorArtDocId] = useState("");

  const loadFile = useCallback(() => {
    if (!fileId) return;
    return apiClient.get<FileDetail>(`/files/${fileId}`).then(setFile);
  }, [fileId]);

  const refreshFile = useCallback(() => {
    if (!fileId) return Promise.resolve();
    return apiClient.get<FileDetail>(`/files/${fileId}`).then(setFile);
  }, [fileId]);

  const patchDocumentStatus = useCallback(
    (documentId: string, status: string) => {
      setFile((prev) =>
        prev
          ? {
              ...prev,
              documents: prev.documents.map((doc) =>
                doc.id === documentId
                  ? { ...doc, processed_status: status as never }
                  : doc,
              ),
            }
          : prev,
      );
    },
    [],
  );

  async function handleAssignClient(clientUserId: string | null) {
    if (!fileId) return;
    setAssignError(null);
    try {
      const updated = await apiClient.patch<FileDetail>(
        `/files/${fileId}/client`,
        {
          client_user_id: clientUserId,
        },
      );
      // PATCH returns PatentFileOut (no documents/deadlines), so merge rather
      // than replace — assigning a client must not blank the rest of the page.
      setFile((prev) =>
        prev ? { ...prev, client_user_id: updated.client_user_id } : prev,
      );
    } catch {
      setAssignError("Müvekkil ataması güncellenemedi.");
    }
  }

  useEffect(() => {
    // Populates the client-assignment dropdown. Failing softly on purpose:
    // a firm with no client accounts is the normal case, and this must not
    // take the whole file page down with it.
    apiClient
      .get<ClientAccount[]>("/clients")
      .then(setClients)
      .catch(() => setClients([]));
  }, []);

  return {
    file,
    setFile,
    loading,
    setLoading,
    clients,
    assignError,
    priorArtDocId,
    setPriorArtDocId,
    loadFile,
    refreshFile,
    patchDocumentStatus,
    handleAssignClient,
  };
}
