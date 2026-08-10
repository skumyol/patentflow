import { StatusTag } from "../../components/StatusTag";
import { formatDate } from "../../lib/status";
import type { AnnuityRecord } from "../../types";

// Annuities sub-section of DeadlinesSection (spec 030). Extracted to keep
// DeadlinesSection under 400 lines. All state comes from useDeadlines via props.
export function AnnuitiesSection({
  ipType,
  annuities,
  annuityError,
  payingYear,
  setPayingYear,
  payForm,
  setPayForm,
  handleAnnuityPay,
}: {
  ipType: string | null;
  annuities: AnnuityRecord[];
  annuityError: string | null;
  payingYear: number | null;
  setPayingYear: React.Dispatch<React.SetStateAction<number | null>>;
  payForm: { paid_date: string; paid_amount: string; is_grace_period: boolean };
  setPayForm: React.Dispatch<
    React.SetStateAction<{
      paid_date: string;
      paid_amount: string;
      is_grace_period: boolean;
    }>
  >;
  handleAnnuityPay: (annuityYear: number) => Promise<void>;
}) {
  if (ipType !== "patent" || annuities.length === 0) return null;

  return (
    <section className="rounded-[22px] border border-line bg-card p-4 shadow-sm">
      <h2 className="mb-4 text-lg font-semibold text-ink">Yıllık ücretler</h2>
      <div className="space-y-2.5">
        {annuities.map((ann) => {
          const paid = ann.status === "paid";
          const isPaying = payingYear === ann.annuity_year;
          return (
            <div
              key={ann.annuity_year}
              className="rounded-2xl border border-line bg-cream/30 p-3"
            >
              <div className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-ink">
                    {ann.annuity_year}. yıl ücreti
                  </p>
                  <p className="text-xs text-muted">
                    Vade: {formatDate(ann.due_date)} · Ek süre:{" "}
                    {formatDate(ann.grace_deadline)}
                    {ann.fee_total != null &&
                      ` · ₺${ann.fee_total.toLocaleString("tr-TR")}`}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  {paid ? (
                    <>
                      <StatusTag variant="green">Ödendi</StatusTag>
                      <span className="text-xs text-muted">
                        {formatDate(ann.paid_date ?? "")}
                      </span>
                    </>
                  ) : ann.is_overdue ? (
                    <StatusTag variant="red">Gecikmiş</StatusTag>
                  ) : ann.is_in_grace ? (
                    <StatusTag variant="bronze">Ek sürede</StatusTag>
                  ) : (
                    <StatusTag variant="neutral">Bekleyen</StatusTag>
                  )}
                </div>
              </div>
              {!paid && !isPaying && (
                <button
                  type="button"
                  onClick={() => {
                    setPayingYear(ann.annuity_year);
                    setPayForm({
                      paid_date: new Date().toISOString().slice(0, 10),
                      paid_amount:
                        ann.fee_total != null ? String(ann.fee_total) : "",
                      is_grace_period: ann.is_in_grace,
                    });
                  }}
                  className="mt-2 text-[11px] text-accent hover:underline"
                >
                  Ödeme kaydet
                </button>
              )}
              {isPaying && (
                <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-3">
                  <label className="block text-xs">
                    <span className="mb-0.5 block text-muted">
                      Ödeme tarihi
                    </span>
                    <input
                      type="date"
                      required
                      value={payForm.paid_date}
                      onChange={(e) =>
                        setPayForm({
                          ...payForm,
                          paid_date: e.target.value,
                        })
                      }
                      className="w-full rounded-[14px] border border-line bg-card px-3 py-1.5 text-sm text-ink focus:border-accent focus:outline-none"
                    />
                  </label>
                  <label className="block text-xs">
                    <span className="mb-0.5 block text-muted">Tutar (₺)</span>
                    <input
                      type="number"
                      step="0.01"
                      required
                      value={payForm.paid_amount}
                      onChange={(e) =>
                        setPayForm({
                          ...payForm,
                          paid_amount: e.target.value,
                        })
                      }
                      className="w-full rounded-[14px] border border-line bg-card px-3 py-1.5 text-sm text-ink focus:border-accent focus:outline-none"
                    />
                  </label>
                  <div className="flex items-end gap-2">
                    <label className="flex items-center gap-1.5 text-xs text-muted">
                      <input
                        type="checkbox"
                        checked={payForm.is_grace_period}
                        onChange={(e) =>
                          setPayForm({
                            ...payForm,
                            is_grace_period: e.target.checked,
                          })
                        }
                      />
                      Ek sürede
                    </label>
                    <button
                      type="button"
                      onClick={() => handleAnnuityPay(ann.annuity_year)}
                      className="rounded-[14px] bg-accent px-3 py-1.5 text-xs font-medium text-cream hover:bg-accent/90"
                    >
                      Kaydet
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setPayingYear(null);
                        setPayForm({
                          paid_date: "",
                          paid_amount: "",
                          is_grace_period: false,
                        });
                      }}
                      className="text-xs text-muted hover:text-ink"
                    >
                      İptal
                    </button>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
      {annuityError && (
        <p className="mt-2 text-xs text-danger">{annuityError}</p>
      )}
    </section>
  );
}
