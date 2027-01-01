"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Badge } from "./Badge";
import { Verdict } from "./Verdict";
import { ask, useEngine, type Decision } from "@/lib/engine";
import { BASE } from "@/lib/site";
import { nothingAgainst, type Claim, type Domain, type Row, type ToolCall } from "@/lib/types";
import { reason } from "@/lib/words";

type Try = { id: string; name: string; true: boolean; line: string; call?: ToolCall; result?: string };
type Checked = { id: string; tab: string; title: string; asked: string; domain: Domain; evidence: Record<string, string>; tries: Try[] };
type Filmed = { id: string; tab: string; title: string; asked: string; script: Film; proofline: Film; read_back: { title: string; value: string }[] };
type Film = { frame: string; right: number; of: number };
export type Story = Checked | Filmed;
export type Answers = Record<string, { checks: Pick<Row, "verdict" | "claims">; full: Pick<Row, "verdict" | "claims"> }>;

const LIMIT = 300;
const against = (claims: Claim[]) => claims.find((c) => c.verdict !== "supported" && !nothingAgainst(c));

/** The first screen: a mistake that is easy to miss, what was asked, what the AI did, and what Proofline makes of it. */
export function Mistakes({ stories, answers }: { stories: Story[]; answers: Answers }) {
  const [id, setId] = useState(stories[0]!.id);
  const story = stories.find((s) => s.id === id)!;
  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="chips" role="group" aria-label="Three mistakes">
        {stories.map((s) => <button key={s.id} type="button" className="chip" aria-pressed={s.id === id} onClick={() => setId(s.id)}>{s.tab}</button>)}
      </div>
      <h1 aria-live="polite">{story.title}</h1>
      <p className="lede">Proofline compares every claim and every tool call of an AI with the evidence, and approves only what it can point to.</p>
      {"tries" in story ? <Live key={id} story={story} answers={answers} /> : <Recording story={story} />}
    </div>
  );
}

function Live({ story, answers }: { story: Checked; answers: Answers }) {
  const engine = useEngine();
  const [id, setId] = useState(story.tries[0]!.id);
  const one = story.tries.find((t) => t.id === id)!;
  const [line, setLine] = useState(one.line);
  const [now, setNow] = useState<{ line: string; try: string; found: { call?: Decision; line: Decision }; ms: number } | null>(null);
  const turn = useRef(0);
  const own = line.trim() !== one.line;

  useEffect(() => {
    if (engine !== "ready" || !line.trim()) return;
    const mine = ++turn.current;
    const timer = setTimeout(async () => {
      const known = { ...(story.domain === "keel" ? { question: story.asked } : {}), ...story.evidence }, read = { ...known, ...(one.result ? { result: one.result } : {}) };
      const verify = (proposal: string | ToolCall, evidence: Record<string, string>) => ask<Decision>({ kind: "verify", case: { domain: story.domain, proposal, evidence, citations: Object.keys(evidence) } });
      try {
        const call = one.call ? await verify(one.call, known) : undefined, said = await verify(line.trim(), read);
        if (mine === turn.current) setNow({ line: line.trim(), try: id, found: { call: call?.result, line: said.result }, ms: said.ms + (call?.ms ?? 0) });
      } catch { if (mine === turn.current) setNow(null); }
    }, 150);
    return () => clearTimeout(timer);
  }, [engine, line, one, id, story]);

  const fresh = now && now.line === line.trim() && now.try === id ? now : null;
  const saved = (part: "call" | "line") => (part === "line" && own ? undefined : answers[`${story.id}/${id}/${part}`]);
  const checks = { call: one.call ? (fresh?.found.call ?? saved("call")?.checks) : undefined, line: fresh?.found.line ?? saved("line")?.checks };
  const wrong = new Set(checks.call?.claims.filter((c) => c.verdict !== "supported" && !nothingAgainst(c)).map((c) => c.text.split(" = ")[0]));
  return (
    <>
      <div className="versus">
        <section className="stack">
          <h2>What was asked</h2>
          <p className="doc said">“{story.asked}”</p>
          {Object.entries(story.evidence).map(([name, text]) => <div key={name}><p className="note">{name === "site" ? "The site list says" : "The notes"}</p><p className="doc">{text}</p></div>)}
        </section>
        <section className="stack">
          <h2>What the AI did</h2>
          {one.call ? (
            <div>
              <p className="note">It called {one.call.tool}</p>
              <ul className="call">{Object.entries(one.call.args).map(([slot, value]) => <li key={slot}>{slot}: {wrong.has(slot) ? <mark className="contradicted">{String(value)}</mark> : String(value)}</li>)}</ul>
              <p className="note">It got</p><p className="call">{one.result?.replace("Tool result: ", "")}</p>
            </div>
          ) : null}
          <label className="field">{one.call ? "It answered. Change the sentence if you like." : "It wrote. Change the line if you like."}
            <textarea rows={3} maxLength={LIMIT} value={line} onChange={(e) => setLine(e.target.value)} />
          </label>
        </section>
        <section className="stack found" aria-label="What Proofline found" aria-live="polite">
          <h2>What Proofline found</h2>
          {one.call ? <Finding what="The call" checks={checks.call} full={saved("call")?.full} /> : null}
          {line.trim() ? <Finding what={one.call ? "The sentence" : "The line"} checks={checks.line} full={saved("line")?.full} /> : <p className="note">Write a sentence to check it.</p>}
        </section>
      </div>
      <div className="row">
        <div className="chips" role="group" aria-label="Change what the AI did">
          {story.tries.map((t) => <button key={t.id} type="button" className="chip" aria-pressed={t.id === id && !own} onClick={() => { setId(t.id); setLine(t.line); }}>{t.name}</button>)}
        </div>
        <span className="note">{engine === "failed" ? "The checks need WebAssembly, which this browser does not offer. You see what they said before."
          : fresh ? `Checked in this browser in ${fresh.ms < 1 ? "under 1" : Math.round(fresh.ms)} ms.` : "Starting the checks in this browser. This is about 5 MB, once."}</span>
        <Link href="/break/" className="button small">Try your own example</Link>
      </div>
    </>
  );
}

/** "BLR-01: 'north boiler' in the request." is short enough for a table of parts and too short for a first page. */
const plainly = (why: string) => why.replace(/^(\S+): '(.+)' in the request\.$/, "The request says “$2”, and that is $1.");

/** A check that objects has the last word on the page. Where no check does, the complete system decided, and that was recorded. */
function Finding({ what, checks, full }: { what: string; checks?: Pick<Row, "verdict" | "claims">; full?: Pick<Row, "verdict" | "claims"> }) {
  if (!checks) return <p className="note">{what} is being checked …</p>;
  const objection = against(checks.claims), shown = objection ? checks : full;
  if (!shown) return (
    <div className="stack" style={{ gap: 6 }}>
      <p><strong>{what}.</strong> No check objects, and nothing is approved without the language model.</p>
      <p className="note">The model is too large for a browser. <Link href="/break/">See how to ask the complete system</Link>.</p>
    </div>
  );
  const claim = objection ?? against(shown.claims) ?? shown.claims.find((c) => c.quotes.length && c.decided_by.startsWith("model")) ?? shown.claims[0]!;
  const quote = claim.quotes.find((q) => q.source !== "question"), refused = objection || shown.verdict !== "supported";       // the question stands in the first column already
  return (
    <div className="stack finding-card" style={{ gap: 6 }}>
      <p>{what}: <Verdict value={shown.verdict} /></p>
      <p>{refused ? <strong>{reason(claim.reason_code)}. </strong> : null}{refused ? plainly(claim.explanation) : "The complete system read it and found what proves it."}</p>
      {quote ? <p className="doc"><mark className={shown.verdict}>{quote.text}</mark></p> : null}
      <p><Badge kind={objection ? "checks" : "recorded"} /></p>
    </div>
  );
}

function Recording({ story }: { story: Filmed }) {
  const film = (one: Film, alt: string) => <img src={`${BASE}/replay/${one.frame}`} width={720} height={760} alt={alt} className="film" />;
  return (
    <>
      <div className="versus">
        <section className="stack">
          <h2>What was asked</h2>
          <p className="doc said">“{story.asked}”</p>
          <p>Four seconds after it opens, the page throws its form away and builds a new one. Nothing on the page says so.</p>
        </section>
        <section className="stack">
          <h2>What a script did</h2>
          {film(story.script, "The form at the end of the script’s run. Every field is empty.")}
          <p>It filled in everything at once and never looked again. <strong>{story.script.right} of {story.script.of} answers arrived.</strong></p>
        </section>
        <section className="stack found" aria-label="What Proofline did">
          <h2>What Proofline did</h2>
          {film(story.proofline, `The form at the end of Proofline’s run. ${story.read_back.map((f) => `${f.title}: ${f.value}`).join(". ")}.`)}
          <p>It waited until the page stood still and read every value back. <strong>{story.proofline.right} of {story.proofline.of} answers arrived.</strong> The consent box is left to the person.</p>
        </section>
      </div>
      <div className="row"><Badge kind="recorded" /><Link href="/replay/" className="button small">Watch it step by step</Link></div>
    </>
  );
}
