/** A table that is wider than the screen scrolls sideways. As a named region with a tab stop, the keyboard can scroll it too. */
export function Scroll({ label, live = false, children }: { label: string; live?: boolean; children: React.ReactNode }) {
  return <div className="scroll" role="region" aria-label={label} tabIndex={0} aria-live={live ? "polite" : undefined}>{children}</div>;
}
