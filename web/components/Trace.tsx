import { Verdict } from "./Verdict";
import type { Claim, Row, Verdict as Kind } from "@/lib/types";
import { reason } from "@/lib/words";

type Step = { name: string; what: React.ReactNode; state?: "did" | "fault" };

/** What each stage did with one case. `fault` names the stage where a wrong verdict started. */
export function Trace({ row, fault }: { row: Row; fault?: string }) {
  const rules = row.claims.filter((c) => c.decided_by.startsWith("rules"));
  const model = row.claims.filter((c) => c.decided_by.startsWith("model"));
  const refuted = rules.some((c) => c.verdict !== "supported" && c.firm !== false);
  const steps: Step[] = [
    { name: "Set untrusted text aside", what: row.warnings?.length ? <Plain lines={row.warnings} /> : "Nothing to set aside." },
    { name: "Typed checks", what: rules.length ? <Findings claims={rules} /> : "No check had anything to say. That is not an approval." },
    { name: "Work out the arithmetic", what: row.notes?.length ? <Plain lines={row.notes} /> : "The sources hold nothing to calculate." },
    { name: "Grounding model reads the claim", what: model.length ? <Findings claims={model} /> : refuted ? "Not asked. A refutation with a fact behind it ends the matter." : "Not needed." },
    { name: "Combine", what: <>The strictest finding wins. <Verdict value={row.error ? "invalid" : (row.verdict as Kind)} /></> },
  ];
  return (
    <ol className="trace">
      {steps.map((s) => (
        <li key={s.name} className={fault === s.name ? "fault" : "did"}>
          <h3>{s.name}{fault === s.name ? " (this is where it went wrong)" : ""}</h3>
          <div style={{ color: "var(--ink-2)", fontSize: 15 }}>{s.what}</div>
        </li>
      ))}
    </ol>
  );
}

function Plain({ lines }: { lines: string[] }) {
  return <ul>{lines.map((l, i) => <li key={i} style={{ padding: 0 }} className="plain">{l}</li>)}</ul>;
}

function Findings({ claims }: { claims: Claim[] }) {
  return (
    <div className="stack" style={{ gap: 6 }}>
      {claims.map((c, i) => (
        <div key={i}><Verdict value={c.verdict} label={reason(c.reason_code)} />{c.firm === false ? <span className="note"> (a doubt)</span> : null} {c.explanation}</div>
      ))}
    </div>
  );
}
