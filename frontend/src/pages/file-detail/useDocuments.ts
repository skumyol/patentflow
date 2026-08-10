import { type ChangeEvent, useCallback, useState } from "react";
import { apiClient } from "../../lib/apiClient";
import type { FileDetail } from "../../types";

// Owns: uploading, uploadError (spec 039).
export function useDocuments(
  fileId: string,
  setFile: React.Dispatch<React.SetStateAction<FileDetail | null>>,
) {
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const handleUpload = useCallback(
    async (event: ChangeEvent<HTMLInputElement>) => {
      const selected = event.target.files?.[0];
      event.target.value = "";
      if (!selected || !fileId) return;
      setUploadError(null);
      setUploading(true);
      try {
        const body = new FormData();
        body.append("file", selected);
        const doc = await apiClient.post<FileDetail["documents"][number]>(
          `/files/${fileId}/documents`,
          body,
        );
        setFile((prev) =>
          prev ? { ...prev, documents: [doc, ...prev.documents] } : prev,
        );
      } catch {
        setUploadError("Belge yüklenemedi.");
      } finally {
        setUploading(false);
      }
    },
    [fileId, setFile],
  );

  return { uploading, uploadError, handleUpload };
}
