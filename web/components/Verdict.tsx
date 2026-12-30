import { VERDICT_NAME, type Verdict as Kind } from "@/lib/types";

const ICONS: Record<Kind, React.ReactNode> = {
  supported: <path d="M3.5 8.5l3 3 6-7" />,
  contradicted: <path d="M4 4l8 8M12 4l-8 8" />,
  insufficient: <path d="M5.4 5.8a2.6 2.6 0 1 1 3.9 2.3c-.9.5-1.3 1-1.3 1.9M8 12.6v.1" />,
};

export function Verdict({ value, label }: { value: Kind | "invalid"; label?: string }) {
  if (value === "invalid") return <span className="verdict invalid">No usable answer</span>;
  return (
    <span className={`verdict ${value}`}>
      <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICONS[value]}</svg>
      {label ?? VERDICT_NAME[value]}
    </span>
  );
}
