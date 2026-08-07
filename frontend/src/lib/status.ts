/** The single place that maps a backend status enum to a Turkish label and a
 * colour variant.
 *
 * The backend stores statuses as English enum strings ("active", "pending",
 * "ready"); nothing else in the UI should render one raw, so every status the
 * user can see gets a helper here rather than a label map per page.
 *
 * Pure functions, deliberately kept out of StatusTag.tsx: no JSX here means
 * `node --test` can run status.test.ts directly (Node strips the types), so
 * the deadline date maths gets a real check without a frontend test runner.
 */

export type Variant = "green" | "red" | "bronze" | "neutral";

export interface Tag {
  variant: Variant;
  label: string;
}

/** Document OCR status. */
export function statusTagFor(status: string): Tag {
  const map: Record<string, Tag> = {
    pending: { variant: "bronze", label: "İşleniyor" },
    processed: { variant: "green", label: "İşlendi" },
    failed: { variant: "red", label: "İşlenemedi" },
  };
  return map[status] ?? { variant: "neutral", label: status };
}

/** AI draft generation/review status. */
export function draftTagFor(status: string): Tag {
  const map: Record<string, Tag> = {
    pending: { variant: "bronze", label: "Hazırlanıyor" },
    ready: { variant: "green", label: "Hazır" },
    failed: { variant: "red", label: "Oluşturulamadı" },
    approved: { variant: "green", label: "Onaylandı" },
    rejected: { variant: "red", label: "Reddedildi" },
  };
  return map[status] ?? { variant: "neutral", label: status };
}

/** Uploaded document kind. */
export function documentTypeLabel(type: string): string {
  const map: Record<string, string> = {
    official_letter: "Resmî yazı",
    petition: "Dilekçe",
    other: "Diğer",
  };
  return map[type] ?? type;
}

/** Keys of `documents.extracted_data` — see backend app/extraction.py's
 * ExtractedData. Unknown keys fall through to the raw key so a version bump on
 * the backend degrades to something readable rather than hiding the field.
 *
 * Declaration order here is the display order: JSONB does not preserve key
 * order, so without an explicit one the fields shuffle between documents. */
const EXTRACTED_FIELDS: Record<string, string> = {
  application_no: "Başvuru no",
  action: "İşlem",
  deadline_days: "Süre (gün)",
  dates: "Tespit edilen tarihler",
  missing_docs: "Eksik evrak",
};

export function extractedFieldLabel(key: string): string {
  return EXTRACTED_FIELDS[key] ?? key;
}

/** Sort position for an extracted-data key. Unknown keys go last, in the order
 * the backend sent them. */
export function extractedFieldOrder(key: string): number {
  const index = Object.keys(EXTRACTED_FIELDS).indexOf(key);
  return index === -1 ? Number.MAX_SAFE_INTEGER : index;
}

/** Patent file status — rendered inline in meta lines, not as a tag. */
export function fileStatusLabel(status: string): string {
  const map: Record<string, string> = {
    active: "Aktif",
    closed: "Kapalı",
    archived: "Arşivlendi",
  };
  return map[status] ?? status;
}

/** IP matter type label (ADR-0008). Returns null for unspecified matters —
 * the caller should not render a badge when this returns null. */
export function ipTypeLabel(ipType: string | null): string | null {
  if (!ipType) return null;
  const map: Record<string, string> = {
    patent: "Patent",
    trademark: "Marka",
    design: "Tasarım",
    utility_model: "Faydalı model",
  };
  return map[ipType] ?? ipType.charAt(0).toUpperCase() + ipType.slice(1);
}

/** Whole days from today to a `YYYY-MM-DD` date. Negative = overdue.
 *
 * Both sides are pinned to UTC midnight before subtracting: `Date.parse` reads
 * a bare `YYYY-MM-DD` as UTC, so comparing it against a local-midnight "today"
 * would shift the answer by a day for every user not on UTC — and "1 gün
 * kaldı" on a deadline that already expired is exactly the failure this
 * product exists to prevent. */
export function daysUntil(dueDate: string, now: Date = new Date()): number {
  const todayUtc = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((Date.parse(dueDate) - todayUtc) / 86_400_000);
}

const RESOLVED_DEADLINE_STATUSES = new Set(["completed", "done", "cancelled"]);

/** Comparator putting the most urgent deadline first.
 *
 * Sorting on due_date alone is wrong: a deadline settled in January has the
 * oldest date, so it floats to the top and pushes a genuinely overdue one out
 * of sight. Resolved deadlines are history — they sort below everything still
 * live, regardless of date. */
export function compareDeadlines(
  a: { status: string; due_date: string },
  b: { status: string; due_date: string },
): number {
  const aResolved = RESOLVED_DEADLINE_STATUSES.has(a.status) ? 1 : 0;
  const bResolved = RESOLVED_DEADLINE_STATUSES.has(b.status) ? 1 : 0;
  if (aResolved !== bResolved) return aResolved - bResolved;
  // ISO dates sort correctly as plain strings.
  return a.due_date.localeCompare(b.due_date);
}

/** Deadline urgency. A deadline tracker whose deadlines all look alike is just
 * a list, so the colour carries urgency and the label carries the count. */
export function deadlineTagFor(
  status: string,
  dueDate: string,
  now: Date = new Date(),
): Tag {
  if (status === "cancelled") {
    return { variant: "neutral", label: "İptal edildi" };
  }
  if (RESOLVED_DEADLINE_STATUSES.has(status)) {
    return { variant: "green", label: "Tamamlandı" };
  }

  const days = daysUntil(dueDate, now);
  if (days < 0) {
    return { variant: "red", label: `${Math.abs(days)} gün gecikti` };
  }
  if (days === 0) {
    return { variant: "red", label: "Bugün son gün" };
  }
  // 14 days is where a TÜRKPATENT response still has room for a
  // draft → review → file cycle; tighter than that has to read as urgent.
  return {
    variant: days <= 14 ? "bronze" : "neutral",
    label: `${days} gün kaldı`,
  };
}

export type DeadlineGroup = "geciken" | "buHafta" | "yaklasan" | "tamamlanan";

/** Section headings for the Süreler screen, in display order. */
export const DEADLINE_GROUP_LABELS: Record<DeadlineGroup, string> = {
  geciken: "Geciken",
  buHafta: "Bu hafta",
  yaklasan: "Yaklaşan",
  tamamlanan: "Tamamlanan",
};

export const DEADLINE_GROUP_ORDER: DeadlineGroup[] = [
  "geciken",
  "buHafta",
  "yaklasan",
  "tamamlanan",
];

/** Which section a deadline belongs in (spec 009).
 *
 * "Bu hafta" is 7 calendar days from today, not "until Sunday" — otherwise the
 * same deadline moves between sections depending on which weekday the user
 * happens to open the app. Today counts as this week, not as overdue: a
 * deadline due today has not been missed yet. */
export function deadlineGroup(
  status: string,
  dueDate: string,
  now: Date = new Date(),
): DeadlineGroup {
  if (RESOLVED_DEADLINE_STATUSES.has(status)) return "tamamlanan";
  const days = daysUntil(dueDate, now);
  if (days < 0) return "geciken";
  if (days <= 7) return "buHafta";
  return "yaklasan";
}

/** Bucket deadlines into display sections, each sorted most-urgent-first.
 * Empty sections are kept out by the caller via `.length` checks. */
export function groupDeadlines<T extends { status: string; due_date: string }>(
  deadlines: T[],
  now: Date = new Date(),
): Record<DeadlineGroup, T[]> {
  const groups: Record<DeadlineGroup, T[]> = {
    geciken: [],
    buHafta: [],
    yaklasan: [],
    tamamlanan: [],
  };
  for (const deadline of deadlines) {
    groups[deadlineGroup(deadline.status, deadline.due_date, now)].push(
      deadline,
    );
  }
  for (const key of DEADLINE_GROUP_ORDER) {
    groups[key].sort(compareDeadlines);
  }
  return groups;
}

/** Turkish-readable `YYYY-MM-DD`. The backend sends ISO dates; the UI should
 * not. Returns the input unchanged if it isn't a date we can parse. */
export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed = Date.parse(value);
  if (Number.isNaN(parsed)) return value;
  return new Date(parsed).toLocaleDateString("tr-TR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    timeZone: "UTC",
  });
}

/** Turkish-readable date + time for an ISO timestamp. Audit events carry a
 * full `created_at` timestamp (spec 014); a date alone loses the "when"
 * that is the whole point of an audit log. Unlike `formatDate`, this does
 * not pin UTC — the timestamp has an offset and should render in the user's
 * local time so "5 minutes ago" reads correctly. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed = Date.parse(value);
  if (Number.isNaN(parsed)) return value;
  return new Date(parsed).toLocaleString("tr-TR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Audit action → Turkish label (spec 014). Unknown actions fall through to
 * the raw string so a new backend action degrades to something readable
 * rather than hiding the row. */
export function auditActionLabel(action: string): string {
  const map: Record<string, string> = {
    "file.create": "Dosya oluşturuldu",
    "file.update": "Dosya güncellendi",
    "file.assign_client": "Müvekkil atandı",
    "document.upload": "Belge yüklendi",
    "deadline.create": "Süre oluşturuldu",
    "deadline.update": "Süre güncellendi",
    "draft.create": "Taslak oluşturuldu",
    "client.create": "Müvekkil hesabı oluşturuldu",
    "password.change": "Şifre değiştirildi",
  };
  return map[action] ?? action;
}

/** Audit target_type → Turkish label, for the filter dropdown. */
export function auditTargetTypeLabel(targetType: string): string {
  const map: Record<string, string> = {
    patent_file: "Dosya",
    deadline: "Süre",
    document: "Belge",
    ai_draft: "Taslak",
    user: "Müvekkil",
  };
  return map[targetType] ?? targetType;
}
