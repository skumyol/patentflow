import { Fragment } from "react";
import { DocUploadCard } from "../../components/DocUploadCard";
import { StatusTag } from "../../components/StatusTag";
import {
  documentTypeLabel,
  extractedFieldLabel,
  extractedFieldOrder,
  formatDate,
  statusTagFor,
} from "../../lib/status";
import { useFileDetail } from "./FileDetailContext";
import { useDocuments } from "./useDocuments";

/** Flatten `extracted_data` into displayable [key, text] pairs, dropping
 * anything the extractor didn't find. Dates arrive as ISO strings inside a
 * list, so arrays get formatted element-wise rather than stringified. */
function extractedEntries(
  data: Record<string, unknown> | null,
): [string, string][] {
  if (!data) return [];
  const entries: [string, string][] = [];
  for (const [key, value] of Object.entries(data)) {
    if (value === null || value === undefined || value === "") continue;
    if (Array.isArray(value)) {
      if (value.length === 0) continue;
      entries.push([
        key,
        value
          .map((v) => (key === "dates" ? formatDate(String(v)) : String(v)))
          .join(", "),
      ]);
    } else {
      entries.push([key, String(value)]);
    }
  }
  return entries.sort(
    ([a], [b]) => extractedFieldOrder(a) - extractedFieldOrder(b),
  );
}

export function DocumentsSection() {
  const { fileId, file, setFile } = useFileDetail();
  const { uploading, uploadError, handleUpload } = useDocuments(
    fileId,
    setFile,
  );

  return (
    <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
      <h2 className="mb-4 text-lg font-semibold text-ink">Belgeler</h2>
      <DocUploadCard
        uploading={uploading}
        error={uploadError}
        onUpload={handleUpload}
      />
      {file!.documents.length === 0 ? (
        <p className="text-sm text-muted">Henüz belge yok.</p>
      ) : (
        <ul className="space-y-3">
          {file!.documents.map((doc) => {
            const tag = statusTagFor(doc.processed_status);
            return (
              <li
                key={doc.id}
                className="rounded-[14px] border border-line p-3"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-medium text-ink">
                      {doc.original_filename ?? "İsimsiz belge"}
                    </p>
                    <p className="text-xs text-muted">
                      {documentTypeLabel(doc.document_type)} ·{" "}
                      {formatDate(doc.upload_date)}
                    </p>
                  </div>
                  <StatusTag variant={tag.variant}>{tag.label}</StatusTag>
                </div>
                {doc.processed_status === "failed" && doc.processing_error && (
                  <p className="mt-2 rounded-xl bg-danger/8 p-2 text-xs text-danger">
                    {doc.processing_error}
                  </p>
                )}
                {/* Extraction fills these in; empty values are dropped so a
                    letter with one useful field doesn't render four dashes. */}
                {extractedEntries(doc.extracted_data).length > 0 && (
                  <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 rounded-xl bg-cream/60 p-3 text-xs">
                    {extractedEntries(doc.extracted_data).map(
                      ([key, value]) => (
                        <Fragment key={key}>
                          <dt className="text-muted">
                            {extractedFieldLabel(key)}
                          </dt>
                          <dd className="text-ink">{value}</dd>
                        </Fragment>
                      ),
                    )}
                  </dl>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
