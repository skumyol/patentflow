import type { ChangeEvent, ReactNode } from "react";

/** Dashed accent-border dropzone-style card wrapping the existing hidden
 * `<input type="file">` upload mechanism. Reference `.doc-card`. */
export function DocUploadCard({
  uploading,
  error,
  onUpload,
  children,
}: {
  uploading: boolean;
  error?: string | null;
  onUpload: (event: ChangeEvent<HTMLInputElement>) => void;
  children?: ReactNode;
}) {
  return (
    <div className="mb-4">
      <label className="block cursor-pointer rounded-[20px] border border-dashed border-accent/35 bg-accent/5 p-6 text-center transition hover:bg-accent/8">
        <strong className="mb-1 block text-lg font-semibold text-ink">
          {uploading ? "Yükleniyor..." : "Belge yükle"}
        </strong>
        <span className="text-sm text-muted">
          PDF, PNG veya JPEG — maksimum 20MB
        </span>
        <input
          type="file"
          className="hidden"
          onChange={onUpload}
          disabled={uploading}
          accept="application/pdf,image/png,image/jpeg"
        />
      </label>
      {error && <p className="mt-2 text-sm text-danger">{error}</p>}
      {children}
    </div>
  );
}
