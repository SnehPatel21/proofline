"use client";

import { useEffect, useRef, useState } from "react";
import { Badge } from "./Badge";
import { ClaimView } from "./ClaimView";
import { Verdict } from "./Verdict";
import { hasApi, post } from "@/lib/api";
import { ask, useEngine, type Addition, type Decision } from "@/lib/engine";
import { slice, type Claim } from "@/lib/types";
import { reason } from "@/lib/words";

type Version = { text: string; status: "accept" | "repaired" | "ask"; decision: Decision; additions: Addition[]; first_attempt: string | null; problems: Claim[]; question: string | null };
type Result = { original: string; original_decision: Decision; versions: Version[] };
export type Item = Result & { id: string; evidence: Record<string, string> };
type Pdf = { text: string; needs_confirmation: boolean; pages: { number: number; order: string; why: string }[]; instructions_found: string[] };

const STATUS: Record<Version["status"], React.ReactNode> = {
  accept: <Verdict value="supported" label="Can be defended" />, repaired: <Verdict value="supported" label="Repaired once, then passed" />, ask: <Verdict value="insufficient" label="Needs an answer from you" />,
};
const EXPIRED = "so the earlier verdict no longer counts.";
const isJob = (source: string) => source.startsWith("job");
const label = (source: string) => (source === "notes" ? "Your notes" : isJob(source) ? "The job description, which never counts as evidence" : source);

/** Every addition works like a button and shows the sentence it rests on. A real <button> cannot wrap inside a sentence, so these are spans. */
function Marked({ text, additions }: { text: string; additions: Addition[] }) {
  const [open, setOpen] = useState<number | null>(null);
  const parts: React.ReactNode[] = [];
  let at = 0;
  additions.forEach((a, i) => {
    const toggle = () => setOpen(open === i ? null : i);
    parts.push(slice(text, at, a.start), <span key={i} role="button" tabIndex={0} className={`span ${a.quote ? "supported" : "insufficient"} ${open === i ? "on" : ""}`} aria-expanded={open === i} onClick={toggle}
      onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } }}>{slice(text, a.start, a.end)}</span>);
    at = a.end;
  });
  const chosen = open === null ? undefined : additions[open];
  return (
    <>
      <p className="doc version-text">{parts}{slice(text, at)}</p>
      <p className="note" aria-live="polite">{chosen ? chosen.quote ? <>From {label(chosen.quote.source).toLowerCase()}: <span className="doc">“{chosen.quote.text}”</span></> : "No sentence in your notes mentions this." : additions.length ? "Underlined words are new. Select them to see where they come from." : "Nothing was added."}</p>
    </>
  );
}

/** The typed checks, run in this browser. They can object, and they can't approve. */
function LiveCheck({ text, evidence }: { text: string; evidence: Record<string, string> }) {
  const engine = useEngine();
  const [found, setFound] = useState<Claim[] | null>(null);
  const [full, setFull] = useState<Decision | "asking" | string | null>(null);
  const cited = Object.keys(evidence).filter((s) => !isJob(s));
  const key = JSON.stringify([text, evidence]);
  const turn = useRef(0);
  useEffect(() => {
    setFull(null);
    if (engine !== "ready" || !text.trim()) return;
    const mine = ++turn.current;
    const timer = setTimeout(() => {
      ask<Decision>({ kind: "verify", case: { proposal: text.trim(), evidence, citations: cited, domain: "resume" } })
        .then(({ result }) => { if (mine === turn.current) setFound(result.claims.filter((c) => c.verdict !== "supported" && c.reason_code !== "NO_OBJECTION")); })
        .catch(() => { if (mine === turn.current) setFound(null); });
    }, 200);
    return () => clearTimeout(timer);
  }, [engine, key]); // eslint-disable-line react-hooks/exhaustive-deps
  const askFull = () => {
    setFull("asking");
    post<Decision>("/verify", { domain: "resume", proposal: text.trim(), evidence, citations: cited, judge: true }).then(setFull, (e: Error) => setFull(e.message));
  };
  if (engine === "failed") return <p className="note">The checks could not start in this browser. They need WebAssembly.</p>;
  if (!found) return <p className="note">Loading the checks. This is about 5 MB, once.</p>;
  return (
    <div className="stack" style={{ gap: 8 }} aria-live="polite">
      {found.length ? found.map((c, i) => <p key={i}><Verdict value={c.verdict} label={reason(c.reason_code)} /> {c.explanation}</p>)
        : <p>No typed check objects. That isn’t an approval: {hasApi ? "ask the complete system for one." : "the language model has to read it too, and that needs the complete system."}</p>}
      <p><Badge kind="checks" /></p>
      {hasApi ? <div className="row"><button type="button" className="button small" disabled={full === "asking"} onClick={askFull}>{full === "asking" ? "Reading …" : "Ask the complete system"}</button>
        {full && full !== "asking" ? typeof full === "string" ? <span className="note">{full}</span> : <><Verdict value={full.error ? "invalid" : full.verdict} /><Badge kind="model" /></> : null}</div> : null}
    </div>
  );
}

/** What Proofline makes of the line as it stands: each part with its own verdict and its own passage. */
function Original({ item, evidence, stale }: { item: Item; evidence: Record<string, string>; stale: boolean }) {
  const { verdict, claims, warnings, error } = item.original_decision;
  return (
    <section className="stack">
      <div className="row"><h2>What the notes say about it</h2>{stale ? null : <><Verdict value={error ? "invalid" : verdict} /><Badge kind="recorded" /></>}</div>
      {stale ? (
        <div className="panel stack"><p><strong>The notes changed, {EXPIRED}</strong></p><LiveCheck text={item.original} evidence={evidence} /></div>
      ) : verdict === "supported" ? <p>Your notes back this line. It is only weak.</p> : (
        <div className="panel"><ClaimView key={item.id} proposal={item.original} evidence={item.evidence} citations={Object.keys(item.evidence).filter((s) => !isJob(s))} claims={claims} warnings={warnings} heading="Your line" /></div>
      )}
    </section>
  );
}

function Card({ version, original, evidence, stale, chosen, onUse }: { version: Version; original: string; evidence: Record<string, string>; stale: boolean; chosen: boolean; onUse: (text: string) => void }) {
  const [draft, setDraft] = useState<string | null>(null);
  const edited = draft !== null && draft !== version.text;
  const gone = version.decision.claims.flatMap((c) => c.quotes).filter((q) => evidence[q.source] !== undefined && !evidence[q.source]!.includes(q.text));
  if (version.status === "ask" && !stale) return (
    <li className="panel stack version">
      <p>{STATUS.ask}</p>
      {version.text === original ? null : <p className="note">No stronger version passed the check. The closest was <del className="doc">{version.text}</del> {version.problems[0]?.explanation}</p>}
      {version.question ? <p>{version.question}</p> : null}
    </li>
  );
  return (
    <li className="panel stack version">
      {draft === null ? <Marked text={version.text} additions={version.additions} /> : (
        <label className="field">Your wording<textarea rows={3} maxLength={1000} value={draft} onChange={(e) => setDraft(e.target.value)} /></label>
      )}
      {edited || stale ? (
        <>
          <p><strong>{edited ? "The wording changed" : "The notes changed"}, {EXPIRED}</strong>{" "}
            {!edited && gone[0] ? <>It rested on a sentence that is gone: <span className="doc">“{gone[0].text}”</span></> : null}</p>
          <LiveCheck text={draft ?? version.text} evidence={evidence} />
        </>
      ) : (
        <>
          <p>{STATUS[version.status]}</p>
          {version.status === "repaired" && version.first_attempt ? (
            <p className="note">The first attempt was <del className="doc">{version.first_attempt}</del> {version.problems[0] ? `It was sent back: ${version.problems[0].explanation}` : ""}</p>
          ) : null}
        </>
      )}
      <div className="row">
        <button type="button" className="button small" aria-pressed={chosen} disabled={chosen} onClick={() => onUse(draft ?? version.text)}>{chosen ? "In use" : "Use this line"}</button>
        <button type="button" className="button small" onClick={() => setDraft(draft === null ? version.text : null)}>{draft === null ? "Edit it" : "Undo my edit"}</button>
      </div>
    </li>
  );
}

export function Editor({ items }: { items: Item[] }) {
  const [own, setOwn] = useState<Item[]>([]);
  const all = [...own, ...items];
  const [id, setId] = useState(items[0]!.id);
  const item = all.find((i) => i.id === id)!;
  const [evidence, setEvidence] = useState(item.evidence);
  const [line, setLine] = useState<string | null>(null);
  const stale = Object.entries(evidence).some(([s, text]) => text !== item.evidence[s]);
  const open = (next: Item) => { setId(next.id); setEvidence(next.evidence); setLine(null); };
  return (
    <div className="stack-lg">
      {hasApi ? <OwnLine onDone={(made) => { setOwn([made, ...own]); open(made); }} /> : null}
      <section className="stack">
        <label className="field" style={{ maxWidth: 720 }}>A line to improve
          <select value={id} onChange={(e) => open(all.find((i) => i.id === e.target.value)!)}>{all.map((i) => <option key={i.id} value={i.id}>{i.original}</option>)}</select>
        </label>
      </section>
      <Original item={item} evidence={evidence} stale={stale} />
      <section className="stack">
        <div className="workbench">
          <div className="stack">
            <h2>The evidence</h2>
            {Object.entries(evidence).map(([source, text]) => (
              <label key={source} className="field">{label(source)}
                <textarea rows={isJob(source) ? 2 : 7} maxLength={4000} value={text} onChange={(e) => setEvidence({ ...evidence, [source]: e.target.value })} />
              </label>
            ))}
            <div className="row">{stale ? <button type="button" className="button small" onClick={() => setEvidence(item.evidence)}>Undo my changes to the notes</button> : <p className="note">Change a number in the notes and watch the verdicts expire.</p>}</div>
          </div>
          <div className="stack">
            <div className="row"><h2>Stronger versions</h2><Badge kind={item.id.startsWith("own-") ? "model" : "recorded"} /></div>
            <div className="chosen">
              <p className="note">{line === null ? "Your line now" : "Your line now. The original stays here in case you want it back."}</p>
              <p className="doc version-text">{line ?? item.original}</p>
              {line === null ? null : <p className="row"><del className="doc">{item.original}</del><button type="button" className="button small" onClick={() => setLine(null)}>Go back to the original</button></p>}
            </div>
            <ul className="stack">
              {item.versions.map((v, i) => <Card key={`${id}/${i}`} version={v} original={item.original} evidence={evidence} stale={stale} chosen={line === v.text} onUse={setLine} />)}
            </ul>
          </div>
        </div>
      </section>
    </div>
  );
}

/** Only with the local server: a line and notes of your own, typed or read from a PDF. */
function OwnLine({ onDone }: { onDone: (item: Item) => void }) {
  const [original, setOriginal] = useState("");
  const [notes, setNotes] = useState("");
  const [pdf, setPdf] = useState<Pdf | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const wait = async (work: () => Promise<void>) => { setBusy(true); setProblem(""); try { await work(); } catch (e) { setProblem(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); } };
  const read = (file: File) => wait(async () => { const found = await post<Pdf>("/documents", file); if (found.needs_confirmation) setPdf(found); else setNotes(found.text); });
  const go = () => wait(async () => {
    const evidence = { notes: notes.trim() };
    const made = await post<Result>("/rewrite", { line: original.trim(), evidence });
    onDone({ ...made, id: `own-${Date.now()}`, evidence });
  });
  return (
    <section className="panel stack">
      <h2>Try a line of your own</h2>
      <p className="note">This runs on your computer and nothing is stored. Use invented details all the same. It takes about a minute when the graphics card holds one model at a time.</p>
      <label className="field">The line<input maxLength={1000} value={original} onChange={(e) => setOriginal(e.target.value)} /></label>
      <label className="field">What really happened<textarea rows={4} maxLength={20000} value={notes} onChange={(e) => setNotes(e.target.value)} /></label>
      <label className="field">Or read the notes from a PDF<input type="file" accept="application/pdf" onChange={(e) => { const file = e.target.files?.[0]; if (file) read(file); }} /></label>
      {pdf ? (
        <div className="stack">
          <p><strong>Please check the reading order first.</strong> {pdf.pages.filter((p) => p.why).map((p) => `Page ${p.number}: ${p.why}`).join(" ")}</p>
          <label className="field">The text as it was read<textarea rows={8} value={pdf.text} onChange={(e) => setPdf({ ...pdf, text: e.target.value })} /></label>
          <div className="row"><button type="button" className="button" onClick={() => { setNotes(pdf.text); setPdf(null); }}>The order is right, use it</button><button type="button" className="button" onClick={() => setPdf(null)}>Discard</button></div>
        </div>
      ) : null}
      <div className="row"><button type="button" className="button primary" disabled={busy || !original.trim() || !notes.trim() || Boolean(pdf)} onClick={go}>{busy ? "Working …" : "Suggest versions"}</button>{problem ? <span role="alert">{problem}</span> : null}</div>
    </section>
  );
}
