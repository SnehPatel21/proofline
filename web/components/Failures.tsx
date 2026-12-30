"use client";

import Link from "next/link";
import { useState } from "react";
import { ClaimView } from "./ClaimView";
import { Verdict } from "./Verdict";
import type { Claim, Verdict as Kind } from "@/lib/types";

export type Failure = {
  id: string; title: string; layer: string; version: string; found_by: string; status: "fixed" | "open"; case?: string;
  evidence?: Record<string, string>; claim?: string; disputed?: string; source?: string; deciding?: string; said?: Kind; should?: Kind;
  cause: string; fix: string; risk: string;
};

const codePoints = (text: string) => Array.from(text).length;

/** The disputed words and the passage that decides them, in the shape the claim view draws. */
function asClaim(f: Failure): Claim[] {
  if (!f.claim || !f.disputed || !f.evidence || !f.source || !f.deciding || !f.should) return [];
  const start = codePoints(f.claim.slice(0, f.claim.indexOf(f.disputed)));
  const text = f.evidence[f.source]!, from = codePoints(text.slice(0, text.indexOf(f.deciding)));
  return [{
    text: f.disputed, verdict: f.should, reason_code: "", explanation: "", start, end: start + codePoints(f.disputed), decided_by: "",
    quotes: [{ source: f.source, version: "", start: from, end: from + codePoints(f.deciding), text: f.deciding }],
  }];
}

export function Failures({ failures, layers }: { failures: Failure[]; layers: Record<string, string> }) {
  const [layer, setLayer] = useState("");
  const shown = failures.filter((f) => !layer || f.layer === layer);
  const used = Object.entries(layers).filter(([key]) => failures.some((f) => f.layer === key));
  return (
    <div className="stack">
      <div className="chips" role="group" aria-label="Where it went wrong">
        <button type="button" className="chip" aria-pressed={!layer} onClick={() => setLayer("")}>All {failures.length}</button>
        {used.map(([key]) => <button key={key} type="button" className="chip" aria-pressed={layer === key} onClick={() => setLayer(key)}>{key[0]!.toUpperCase() + key.slice(1)}</button>)}
      </div>
      {layer ? <p className="note">{layers[layer]}.</p> : null}
      <div className="cases">
        {shown.map((f, i) => (
          <details key={f.id} id={f.id} className="failure" open={i === 0 && !layer}>
            <summary>
              <span className="failure-title">{f.title}</span>
              <span className="case-meta"><span>{f.layer[0]!.toUpperCase() + f.layer.slice(1)}</span><span>{f.version}</span><span>Found by: {f.found_by.toLowerCase()}</span><span>{f.status === "fixed" ? "Fixed" : "Still open"}</span></span>
            </summary>
            <div className="stack failure-body">
              {f.claim && f.evidence ? (
                <>
                  <ClaimView bare proposal={f.claim} evidence={f.evidence} citations={Object.keys(f.evidence)} claims={asClaim(f)} />
                  {f.said && f.should ? <p className="row" style={{ gap: "6px 20px" }}><span>It said <Verdict value={f.said} /></span><span>It should have said <Verdict value={f.should} /></span></p> : null}
                </>
              ) : null}
              <dl className="reasons">
                <dt>Cause</dt><dd>{f.cause}</dd>
                <dt>{f.status === "fixed" ? "Fix" : "What a fix would take"}</dt><dd>{f.fix}</dd>
                <dt>What a careless fix would break</dt><dd>{f.risk}</dd>
              </dl>
              {f.case ? <p className="note"><Link href={`/evidence/${f.case}/`}>See what the current version says about this case</Link></p> : null}
            </div>
          </details>
        ))}
      </div>
    </div>
  );
}
