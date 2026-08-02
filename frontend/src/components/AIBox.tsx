import type { ReactNode } from "react";

/** Dark AI/draft box — gold small-caps label, cream body text.
 * Reference `.ai-box` / `.draft-card`. */
export function AIBox({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <div className="relative overflow-hidden rounded-[20px] bg-dark-2 p-4 text-cream">
      {/* gold glow accent — reference `.ai-box:after` */}
      <div
        className="pointer-events-none absolute -right-8 -top-8 h-32 w-32 rounded-full bg-gold/16"
        aria-hidden
      />
      <p className="relative mb-2 text-xs font-bold uppercase tracking-[0.08em] text-gold/80">
        {label}
      </p>
      <div className="relative text-sm text-cream/82">{children}</div>
    </div>
  );
}
