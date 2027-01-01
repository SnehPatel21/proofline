import type { Metadata } from "next";
import { Badge } from "@/components/Badge";
import { CaseList, type Entry } from "@/components/CaseList";
import { allCases, currentRow, SPLITS } from "@/lib/data";
import { proposalText } from "@/lib/types";

export const metadata: Metadata = { title: "Evidence", description: "Every benchmark case, with the claim tied to the sentence that proves or refutes it." };

export default function EvidencePage() {
  const entries: Entry[] = [...allCases().values()].flatMap((c) => {
    const row = currentRow(c.id)?.row;
    return row ? [{ id: c.id, text: proposalText(c.proposal), call: typeof c.proposal !== "string", split: c.split, kind: c.phenomenon, label: c.verdict, said: row.error ? "invalid" as const : row.verdict,
      asks: row.error ? "The model gave no usable answer, so somebody has to read this one." : row.verdict === "insufficient" ? row.question ?? "What record shows this?" : "" }] : [];
  });
  const present = new Set(entries.map((e) => e.split));
  return (
    <div className="stack-lg">
      <section className="stack">
        <h1>Every claim, tied to its evidence</h1>
        <p><Badge kind="recorded" /></p>
        <p className="lede">Open a case and decide for yourself. Then see what Proofline said, and which sentence in the record it relied on.</p>
      </section>
      <CaseList entries={entries} splits={SPLITS.filter((s) => present.has(s.key)).map(({ key, name }) => ({ key, name }))} />
    </div>
  );
}
