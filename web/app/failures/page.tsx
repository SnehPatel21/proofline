import type { Metadata } from "next";
import Link from "next/link";
import { Failures, type Failure } from "@/components/Failures";
import { Trace } from "@/components/Trace";
import { Verdict } from "@/components/Verdict";
import { allCases, currentRow, readJson, SPLITS } from "@/lib/data";
import { faultOf, STAGES } from "@/lib/fault";
import { proposalText } from "@/lib/types";

export const metadata: Metadata = { title: "Failures", description: "Every kind of mistake Proofline made: the words in dispute, the passage that decides them, the cause and the fix." };

export default function FailuresPage() {
  const { failures, layers } = readJson<{ failures: Failure[]; layers: Record<string, string> }>("evals", "failures.json");
  const wrong = SPLITS.flatMap(({ key, name }) => [...allCases().values()].filter((c) => c.split === key).flatMap((item) => {
    const now = currentRow(item.id);
    const fault = now && faultOf(now.row, item.verdict);
    return now && fault ? [{ item, row: now.row, fault, set: name }] : [];
  }));
  const total = [...allCases().values()].filter((c) => currentRow(c.id)).length;
  const unsafe = wrong.filter((w) => w.row.verdict === "supported" && !w.row.error).length;
  return (
    <div className="stack-lg">
      <section className="stack">
        <h1>What went wrong, and why</h1>
        <p className="lede">The hardest mistake comes first. Each entry shows the words in dispute, the passage that decides them, the cause, and what a careless fix would break.</p>
      </section>
      <Failures failures={failures} layers={layers} />
      <section className="stack">
        <h2>Still wrong today</h2>
        <p className="prose">
          The current version gets {wrong.length} of {total} benchmark cases wrong, counting every set. {unsafe ? `${unsafe} of them ${unsafe === 1 ? "is a false claim" : "are false claims"} it approved.` : "None of them is a false claim it approved."}{" "}
          Open one to follow it through the pipeline to the step where it went wrong.
        </p>
        <ul className="row note" style={{ gap: "4px 24px" }}>
          {Object.entries(STAGES).map(([key, s]) => [s.name, wrong.filter((w) => w.fault === key).length] as const).filter(([, n]) => n).map(([name, n]) => <li key={name}>{name}: {n}</li>)}
        </ul>
        <div className="cases">
          {wrong.map(({ item, row, fault, set }) => (
            <details key={item.id} className="failure">
              <summary>
                <span className="case-text">{proposalText(item.proposal)}</span>
                <span className="case-meta"><span>{set}</span><span>It said <Verdict value={row.error ? "invalid" : row.verdict} /></span><span>The label says <Verdict value={item.verdict} /></span></span>
              </summary>
              <div className="stack failure-body">
                <div>{Object.entries(item.evidence).map(([source, text]) => <p key={source}><span className="mono note">{source}</span> <span className="doc">{text}</span></p>)}</div>
                <p className="note">Why the label says so: {item.reason}</p>
                <Trace steps={row.trace} fault={fault} />
                <p className="note"><Link href={`/evidence/${item.id}/`}>Open this case</Link></p>
              </div>
            </details>
          ))}
        </div>
      </section>
    </div>
  );
}
