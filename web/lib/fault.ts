import type { Row, Verdict } from "./types";

/** The stages of a run by the name they have in the run files, in the order they happen. */
export const STAGES: Record<string, { name: string; what: string }> = {
  sources: { name: "Read the sources", what: "Only cited texts count. Instructions, job ads and empty texts are set aside." },
  claims: { name: "Take the line apart", what: "A line can hold several claims, and each has to hold by itself." },
  numbers: { name: "Compare the numbers", what: "Code reads amounts, dates and limits, does the arithmetic and compares the units." },
  people: { name: "Check who did it", what: "Whose work was it, alone or with others, as a lead or as a member?" },
  wording: { name: "Check titles and status", what: "Is something merged, finished, won or only planned? Is the title on record?" },
  plant: { name: "Check equipment, unit and time", what: "Each part of a tool call or an answer has to match the request and the tool result." },
  reading: { name: "Read the claim against the evidence", what: "The language model reads it and has to copy the words that prove it." },
  overstatement: { name: "Ask whether it says too much", what: "The model reads the line again and looks for words that go beyond the record." },
  doubts: { name: "Settle the doubts", what: "The model gets each objection of a check and says whether it holds." },
  each: { name: "Read each claim alone", what: "Read together, three true claims can carry a false one through." },
  decision: { name: "Decide", what: "The strictest finding wins. Without a sentence behind it, nothing is approved." },
};

/** The stage where a wrong verdict started, read from the trace that was saved with it. */
export function faultOf(row: Row, label: Verdict): string | undefined {
  if (!row.error && row.verdict === label) return undefined;
  if (row.error || row.verdict === "supported") return "reading";      // it approved, or gave no answer
  const steps = (row.trace ?? []).filter((s) => s.stage !== "decision" && s.stage !== "sources");
  return (steps.find((s) => s.outcome === "refused") ?? steps.find((s) => s.outcome === "doubted"))?.stage ?? "reading";
}
