import { createContext, useContext } from "react";
import type { FileDetail } from "../../types";

// Shared context for the file-detail page sections (spec 039). Only the
// fields that more than one section needs live here; section-specific state
// stays in the per-section hooks. `clients` and `assignError` are NOT here
// because only the header reads them.
interface FileDetailContextValue {
  fileId: string;
  file: FileDetail | null;
  loading: boolean;
  refreshFile: () => Promise<void>;
  // WebSocket-driven document status patch (called by the parent's
  // WebSocket subscriber, consumed by DocumentsSection).
  patchDocumentStatus: (documentId: string, status: string) => void;
  // setFile is needed by useDocuments (prepend uploaded doc) and
  // useDeadlines (create/update/status-change deadlines). Exposed here
  // rather than passed as a prop to every section.
  setFile: React.Dispatch<React.SetStateAction<FileDetail | null>>;
  // loadFile is needed by useDeadlines for rollback on status-change error.
  loadFile: () => Promise<void> | undefined;
}

export const FileDetailContext = createContext<FileDetailContextValue | null>(
  null,
);

export function useFileDetail(): FileDetailContextValue {
  const ctx = useContext(FileDetailContext);
  if (!ctx)
    throw new Error("useFileDetail must be used within FileDetailContext");
  return ctx;
}
