export type Verdict = "supported" | "contradicted" | "insufficient";
export type Quote = { source: string; version: string; start: number; end: number; text: string };
export type Claim = {
  text: string; verdict: Verdict; reason_code: string; explanation: string; quotes: Quote[];
  start: number; end: number; decided_by: string; firm?: boolean;
};
/** What the checks say when none of them objects. It is no finding against the claim. */
export const nothingAgainst = (c: Claim) => c.reason_code === "NO_OBJECTION" || c.reason_code === "SLOT_NOT_CHECKED";
/** One stage of a run: what it found, the passages it used, how long it took and how many answers of a model it needed. */
export type Stage = { stage: string; outcome: "passed" | "doubted" | "refused" | "silent"; found: string[]; quotes: Quote[]; ms: number; full: number; brief: number };
export type Domain = "resume" | "keel" | "general";
export type ToolCall = { tool: string; args: Record<string, unknown> };
export type Case = {
  id: string; domain: Domain; split: string; proposal: string | ToolCall;
  evidence: Record<string, string>; citations: string[];
  family: string; phenomenon: string; verdict: Verdict; reason: string; pair?: string;
};
export type Row = {
  verdict: Verdict; claims: Claim[]; error?: string | null; explanation?: string; question?: string | null;
  warnings?: string[]; notes?: string[]; latency_ms?: number; model_ms?: number | null; trace?: Stage[];
};
export type Rate = { count: number; of: number; rate: number | null; interval95: [number, number] | null };
export type Score = {
  cases: number; correct: Rate; false_approvals: Rate; supported_retained: Rate; pairs_correct: Rate; invalid_responses: Rate;
  sent_to_review: Rate; confusion: Record<Verdict, Record<Verdict | "invalid", number>>; by_phenomenon: Record<string, Rate>;
  latency_ms: { p50: number | null; p95: number | null }; tokens: { prompt: number; completion: number };
};
export type Run = {
  run_id: string; version: string; approach: string; label: string; split: string; trial: number; created_at: string; commit: string;
  models: string[]; prompts: string[]; score: Score; rows: Record<string, Row>;
};

export const VERDICT_NAME: Record<Verdict, string> = { supported: "Supported", contradicted: "Contradicted", insufficient: "Not enough evidence" };

/** Python counts code points and JavaScript counts UTF-16 units, so offsets are applied to code points. */
export function slice(text: string, start: number, end?: number): string {
  return Array.from(text).slice(start, end).join("");
}

export function showCall(call: ToolCall): string {
  return `${call.tool}(${Object.entries(call.args).map(([k, v]) => `${k}: ${String(v)}`).join(", ")})`;
}

export function proposalText(proposal: string | ToolCall): string {
  return typeof proposal === "string" ? proposal : showCall(proposal);
}
