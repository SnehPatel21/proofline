import type { Row, Verdict } from "./types";

export const STAGES = ["Set untrusted text aside", "Typed checks", "Work out the arithmetic", "Grounding model reads the claim", "Combine"] as const;
export type Stage = (typeof STAGES)[number];

/** The stage where a wrong verdict started, read from the trace that was saved with it. */
export function faultOf(row: Row, label: Verdict): Stage | undefined {
  if (!row.error && row.verdict === label) return undefined;
  const objections = row.claims.filter((c) => c.decided_by.startsWith("rules") && c.verdict !== "supported");
  if (row.error || row.verdict === "supported") return "Grounding model reads the claim";      // it approved, or gave no answer
  if (objections.some((c) => c.firm !== false)) return "Typed checks";                          // a refutation nobody could overrule
  return label !== "supported" && objections.length ? "Typed checks" : "Grounding model reads the claim";   // a doubt names the kind of problem
}
