"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Badge } from "./Badge";
import { ClaimView } from "./ClaimView";
import { Trace } from "./Trace";
import { Verdict } from "./Verdict";
import { hasApi, post } from "@/lib/api";
import { ask, useEngine, type Decision } from "@/lib/engine";
import { REPOSITORY } from "@/lib/site";
import type { Domain, Row } from "@/lib/types";

type Twist = { id: string; name: string; claim: string; true: boolean; evidence?: Record<string, string> };
export type Preset = Twist & { domain: Domain; evidence: Record<string, string>; twists: Twist[] };
export type Saved = Record<string, Pick<Row, "verdict" | "claims" | "latency_ms" | "warnings" | "trace">>;
type Attempt = { claim: string; evidence: Record<string, string>; domain: Domain };
const DOMAINS: readonly string[] = ["resume", "keel", "general"] satisfies Domain[];

const LIMIT = 1000;
const pack = (a: Attempt) => btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify([a.domain, a.claim, a.evidence])))).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");

function unpack(hash: string): Attempt | null {
  try {
    const bytes = Uint8Array.from(atob(hash.replaceAll("-", "+").replaceAll("_", "/")), (c) => c.charCodeAt(0));
    const [domain, claim, evidence] = JSON.parse(new TextDecoder().decode(bytes)) as [string, unknown, unknown];
    if (!DOMAINS.includes(domain) || typeof claim !== "string" || typeof evidence !== "object" || !evidence) return null;
    const texts = Object.entries(evidence as Record<string, unknown>).filter((e): e is [string, string] => /^e\d$/.test(e[0]) && typeof e[1] === "string");
    return texts.length ? { domain: domain as Domain, claim: claim.slice(0, LIMIT), evidence: Object.fromEntries(texts.map(([k, v]) => [k, v.slice(0, 4 * LIMIT)])) } : null;
  } catch { return null; }
}

/** The issue form that the complete system answers, with this attempt already in it. */
function issue(a: Attempt): string {
  const fields = { template: "break-it.yml", title: `Break it: ${a.claim.slice(0, 70)}`, claim: a.claim, evidence: Object.values(a.evidence).filter((v) => v.trim()).join("\n\n"), about: a.domain === "resume" ? "A résumé" : "Something else" };
  return `${REPOSITORY}/issues/new?${new URLSearchParams(fields)}`;
}

export function BreakIt({ presets, saved, record }: { presets: Preset[]; saved: Saved; record: { passed: number; false: number; caught: number; set: string } | null }) {
  const engine = useEngine();
  const [preset, setPreset] = useState(presets[0]!);
  const [twist, setTwist] = useState<string>("start");
  const [attempt, setAttempt] = useState<Attempt>({ claim: presets[0]!.claim, evidence: presets[0]!.evidence, domain: presets[0]!.domain });
  const [decision, setDecision] = useState<Decision | null>(null);
  const [checked, setChecked] = useState<Attempt | null>(null);
  const [ms, setMs] = useState(0);
  const [full, setFull] = useState<{ state: "asking" | "failed"; why?: string } | { state: "done"; decision: Decision } | null>(null);
  const [copied, setCopied] = useState(false);
  const turn = useRef(0);

  const load = useCallback((p: Preset, t?: Twist) => {
    setPreset(p); setTwist(t?.id ?? "start"); setFull(null);
    setAttempt({ claim: t?.claim ?? p.claim, evidence: { ...p.evidence, ...t?.evidence }, domain: p.domain });
  }, []);
  const edit = (change: Partial<Attempt>) => { setAttempt((a) => ({ ...a, ...change })); setTwist(""); setFull(null); };

  useEffect(() => {
    const shared = window.location.hash.length > 1 ? unpack(window.location.hash.slice(1)) : null;
    if (shared) { setAttempt(shared); setTwist(""); }
  }, []);

  useEffect(() => {
    if (engine !== "ready" || !attempt.claim.trim()) return;
    const mine = ++turn.current;
    const timer = setTimeout(() => {
      const evidence = Object.fromEntries(Object.entries(attempt.evidence).filter(([, v]) => v.trim()));
      ask<Decision>({ kind: "verify", case: { proposal: attempt.claim.trim(), evidence, citations: Object.keys(evidence), domain: attempt.domain } }).then(({ result, ms: spent }) => {
        if (mine !== turn.current) return;
        setDecision(result); setChecked({ ...attempt, claim: attempt.claim.trim(), evidence }); setMs(spent);
      }).catch(() => { if (mine === turn.current) setDecision(null); });
    }, 200);
    return () => clearTimeout(timer);
  }, [attempt, engine]);

  const clean = decision?.claims.some((c) => c.reason_code === "NO_OBJECTION") ?? false;
  const known = twist ? saved[`${preset.id}/${twist}`] : undefined;
  const sources = useMemo(() => Object.keys(attempt.evidence), [attempt.evidence]);
  const share = async () => {
    const link = `${window.location.origin}${window.location.pathname}#${pack(attempt)}`;
    window.history.replaceState(null, "", link);
    try { await navigator.clipboard.writeText(link); setCopied(true); setTimeout(() => setCopied(false), 2000); } catch { setCopied(false); }
  };
  const askFull = async () => {
    setFull({ state: "asking" });
    try {
      const evidence = Object.fromEntries(Object.entries(attempt.evidence).filter(([, v]) => v.trim()));
      setFull({ state: "done", decision: await post<Decision>("/verify", { domain: attempt.domain, proposal: attempt.claim.trim(), evidence, citations: Object.keys(evidence), judge: true }) });
    } catch (error) { setFull({ state: "failed", why: error instanceof Error ? error.message : String(error) }); }
  };

  return (
    <div className="stack-lg">
      <section className="stack">
        <div className="stack" style={{ gap: 10 }}>
          <h2 id="start">Pick a record</h2>
          <div className="chips" role="group" aria-labelledby="start">
            {presets.map((p) => <button key={p.id} type="button" className="chip" aria-pressed={preset.id === p.id && twist !== ""} onClick={() => load(p)}>{p.name}</button>)}
          </div>
        </div>
        <div className="stack" style={{ gap: 10 }}>
          <h2 id="twist">Twist the claim, or write your own</h2>
          <div className="chips" role="group" aria-labelledby="twist">
            {preset.twists.map((t) => <button key={t.id} type="button" className="chip" aria-pressed={twist === t.id} onClick={() => load(preset, t)}>{t.name}</button>)}
          </div>
        </div>
        <div className="columns">
          <div className="stack">
            {sources.map((id, i) => (
              <label className="field" key={id}>{i === 0 ? "The record" : `Another source (${id})`}
                <textarea rows={i === 0 ? 4 : 2} maxLength={4 * LIMIT} value={attempt.evidence[id]} onChange={(e) => edit({ evidence: { ...attempt.evidence, [id]: e.target.value } })} />
              </label>
            ))}
            {sources.length < 6 ? <div><button type="button" className="button small" onClick={() => edit({ evidence: { ...attempt.evidence, [`e${sources.length + 1}`]: "" } })}>Add a source</button></div> : null}
          </div>
          <label className="field">The claim
            <textarea rows={4} maxLength={LIMIT} value={attempt.claim} onChange={(e) => edit({ claim: e.target.value })} />
          </label>
        </div>
      </section>

      <section className="panel stack" aria-live="polite" aria-label="Result">
        {engine === "failed" ? <p>The checks could not start in this browser. They need WebAssembly, so please try a current version of Chrome, Firefox, Safari or Edge.</p>
          : !decision || !checked ? <p className="note">Loading the checks. This is about 5 MB, once.</p> : (
            <>
              <Outcome clean={clean} decision={decision} known={known} record={record} />
              <p className="row" style={{ gap: "4px 20px" }}>
                {known ? <Badge kind="recorded">complete system{known.latency_ms ? `, ${(known.latency_ms / 1000).toFixed(1)} s` : ""}</Badge> : null}
                {full?.state === "done" ? <Badge kind="model" /> : null}
                <Badge kind="checks">{ms < 1 ? "under 1" : Math.round(ms)} ms in this browser</Badge>
              </p>
              <ClaimView key={JSON.stringify(checked)} proposal={checked.claim} evidence={checked.evidence} citations={Object.keys(checked.evidence)} warnings={decision.warnings}
                claims={known ? known.claims : full?.state === "done" ? full.decision.claims : decision.claims.filter((c) => c.reason_code !== "NO_OBJECTION")} />
              {full?.state === "done" ? <p>The complete system says: <Verdict value={full.decision.error ? "invalid" : full.decision.verdict} /></p> : null}
              {full?.state === "failed" ? <p className="note">The complete system could not answer: {full.why}</p> : null}
              <details key={known ? "saved" : full?.state === "done" ? "full" : "checks"}>
                <summary>See what each stage did</summary>
                <div style={{ marginTop: 8 }}><Trace steps={known ? known.trace : full?.state === "done" ? full.decision.trace : decision.trace} /></div>
              </details>
              <div className="row">
                {hasApi ? <button type="button" className="button primary" disabled={full?.state === "asking"} onClick={askFull}>{full?.state === "asking" ? "Reading …" : "Ask the complete system"}</button>
                  : <a className="button primary" href={issue(attempt)} target="_blank" rel="noreferrer">Ask the complete system on GitHub</a>}
                <button type="button" className="button" onClick={share}>{copied ? "Link copied" : "Copy a link to this"}</button>
                {hasApi ? <a className="button" href={issue(attempt)} target="_blank" rel="noreferrer">Report a wrong verdict</a> : null}
              </div>
              <p className="note">{hasApi ? "Nothing you type leaves this computer until you share it." : "Nothing you type leaves this page until you share it. The button opens a public issue with your example in it, so use an invented one. Once the maintainer lets it run, the complete system reads it on GitHub’s own computers and answers below the issue. Without a graphics card that takes a few minutes. The same system also runs on your own computer, where nothing is sent anywhere."}</p>
            </>
          )}
      </section>
    </div>
  );
}

function Outcome({ clean, decision, known, record }: { clean: boolean; decision: Decision; known?: Saved[string]; record: { passed: number; false: number; caught: number; set: string } | null }) {
  if (known) {
    const refused = known.verdict !== "supported";
    const alone = !clean ? "The typed checks caught it on their own." : refused ? "The typed checks let it through. The grounding model caught it." : "No check objects, and the grounding model found the sentence that proves it.";
    return <div className="stack" style={{ gap: 6 }}><h2><Verdict value={known.verdict} /></h2><p className="lede">{alone}</p></div>;
  }
  if (!clean) return <div className="stack" style={{ gap: 6 }}><h2><Verdict value={decision.verdict} /></h2><p className="lede">Caught by the typed checks. Rephrase it and see if it holds.</p></div>;
  return (
    <div className="stack" style={{ gap: 6 }}>
      <h2>No objection, and no approval either</h2>
      <p className="lede">Your claim got past the typed checks. The complete system would now ask its language model, which is too large for a browser.
        {record ? ` On the ${record.set}, ${record.passed} of ${record.false} false claims got this far, and the model stopped ${record.caught} of them.` : ""} If your claim is false, you found something worth reporting.</p>
    </div>
  );
}
