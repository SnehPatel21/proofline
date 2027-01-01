"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ClaimView } from "./ClaimView";
import { Verdict } from "./Verdict";
import { VERDICT_NAME, type Case, type Row, type Verdict as Kind } from "@/lib/types";

const KINDS: Kind[] = ["supported", "contradicted", "insufficient"];
const HELP: Record<Kind, string> = { supported: "The record backs every part of it.", contradicted: "The record says something else.", insufficient: "The record doesn't settle it." };
export const ALWAYS_SHOW = "proofline.show-verdicts";

/** The verdict stays covered until the visitor has made their own call, or asks to see it. */
export function CaseReveal({ item, row, pair, compact = false, onNext, children }: { item: Case; row: Row; pair?: Case; compact?: boolean; onNext?: () => void; children?: React.ReactNode }) {
  const [guess, setGuess] = useState<Kind | "skipped" | null>(null);
  useEffect(() => { if (!compact && localStorage.getItem(ALWAYS_SHOW) === "1") setGuess("skipped"); }, [compact]);
  const open = guess !== null;
  const verdict: Kind | "invalid" = row.error ? "invalid" : row.verdict;
  const right = verdict === item.verdict;
  return (
    <div className="guess">
      <ClaimView proposal={item.proposal} evidence={item.evidence} citations={item.citations} claims={open ? row.claims : []}
        warnings={open ? row.warnings : []} heading={typeof item.proposal !== "string" ? "A tool call" : { keel: "An assistant’s answer", resume: "A résumé line", general: "A claim" }[item.domain]} />
      {!open ? (
        <div className="stack" role="group" aria-label="Your verdict">
          <p>{typeof item.proposal === "string" ? "Does the record back this up?" : "Is this the call the person asked for?"}</p>
          <div className="options">
            {KINDS.map((k) => <button key={k} type="button" className="button" title={HELP[k]} onClick={() => setGuess(k)}>{VERDICT_NAME[k]}</button>)}
            {compact ? null : <button type="button" className="button" style={{ borderColor: "transparent", background: "none" }} onClick={() => setGuess("skipped")}>Just show me</button>}
          </div>
        </div>
      ) : (
        <div className="stack" aria-live="polite">
          <dl className="figures">
            {guess !== "skipped" ? <div className="figure"><dt className="name">You said</dt><dd><Verdict value={guess} /></dd></div> : null}
            <div className="figure"><dt className="name">Proofline said</dt><dd><Verdict value={verdict} /></dd>
              {row.latency_ms !== undefined ? <dd className="detail">in {row.latency_ms < 100 ? "under 0.1" : (row.latency_ms / 1000).toFixed(1)} s</dd> : null}</div>
            <div className="figure"><dt className="name">The label says</dt><dd><Verdict value={item.verdict} /></dd><dd className="detail">{item.reason}</dd></div>
          </dl>
          {right ? null : <p><strong>Proofline is wrong here.</strong> {item.verdict !== "supported" && verdict === "supported" ? "It approved something the record does not back." : item.verdict === "supported" ? "It refused something true." : "It refused the claim but named the wrong kind of problem."}</p>}
          {row.question && !right ? null : row.question ? <p className="note">It would ask the person: “{row.question}”</p> : null}
          {pair ? (
            <p className="note">
              One change away: <span className="doc">{typeof pair.proposal === "string" ? `“${pair.proposal}”` : <code>{Object.values(pair.proposal.args).join(", ")}</code>}</span>{" "}
              is <Link href={`/evidence/${pair.id}/`}>the other half of this pair</Link>.
            </p>
          ) : null}
        </div>
      )}
      {open ? children : null}
      {onNext && open ? <div><button type="button" className="button" onClick={onNext}>Next one</button></div> : null}
    </div>
  );
}
