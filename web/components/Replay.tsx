"use client";

import { useEffect, useState } from "react";
import { Badge } from "./Badge";
import { Scroll } from "./Scroll";
import { BASE } from "@/lib/site";
import type { Quote } from "@/lib/types";

export type Step = { ms: number; kind: string; what: string; note: string; frame?: string };
export type Field = { title: string; status: string; value: string; why: string; question: string; quotes: Quote[]; refills: number };
export type Recording = { browser: string; approach: "assistant" | "naive"; steps: Step[]; fields: Field[]; problems: string[]; right: number; of: number };
export type Scenario = { key: string; name: string; about: string; recordings: Recording[] };

const BROWSERS: Record<string, string> = { chromium: "Chromium", firefox: "Firefox" };
const WHO = { naive: "A script that doesn’t look", assistant: "Proofline" } as const;
const STATUS: Record<string, string> = { needs_person: "Left for the person", protected: "Never touched", left_blank: "Optional, left blank", kept_user_value: "Kept what the person typed" };
const title = (s: Step) => (s.kind === "open" ? "Opened the page" : s.what);
const detail = (s: Step) => (s.kind === "fill" && s.note && !s.note.endsWith(".") ? `Entered “${s.note}” and read it back` : s.note);

export function Replay({ scenarios }: { scenarios: Scenario[] }) {
  const [key, setKey] = useState(scenarios[0]!.key);
  const [who, setWho] = useState<Recording["approach"]>("naive");
  const [browser, setBrowser] = useState("chromium");
  const [at, setAt] = useState(0);
  const [playing, setPlaying] = useState(false);
  const scenario = scenarios.find((s) => s.key === key)!;
  const both = scenario.recordings.some((r) => r.approach === "naive");
  const recording = scenario.recordings.find((r) => r.browser === browser && r.approach === (both ? who : "assistant")) ?? scenario.recordings[0]!;
  const steps = recording.steps;
  const step = steps[Math.min(at, steps.length - 1)]!;

  useEffect(() => { setAt(0); setPlaying(false); for (const s of steps) if (s.frame) new Image().src = `${BASE}/replay/${s.frame}`; }, [steps]);
  useEffect(() => {
    if (!playing) return;
    if (at >= steps.length - 1) { setPlaying(false); return; }
    const wait = Math.min(1800, Math.max(700, steps[at + 1]!.ms - steps[at]!.ms));
    const timer = setTimeout(() => setAt(at + 1), wait);
    return () => clearTimeout(timer);
  }, [playing, at, steps]);

  const choice = (value: string, now: string, set: () => void, name: string) => <button key={value} type="button" className="chip" aria-pressed={value === now} onClick={set}>{name}</button>;
  return (
    <div className="stack">
      <div className="chips" role="group" aria-label="Form">{scenarios.map((s) => choice(s.key, key, () => setKey(s.key), s.name))}</div>
      <p className="prose">{scenario.about}</p>
      <div className="row" style={{ gap: "12px 28px" }}>
        {both ? <div className="chips" role="group" aria-label="Who fills it in">{(["naive", "assistant"] as const).map((w) => choice(w, who, () => setWho(w), WHO[w]))}</div> : null}
        <div className="chips" role="group" aria-label="Browser">{Object.entries(BROWSERS).map(([k, name]) => choice(k, browser, () => setBrowser(k), name))}</div>
      </div>
      <div className="player">
        <figure className="stack" style={{ gap: 12 }}>
          {step.frame ? <img src={`${BASE}/replay/${step.frame}`} width={720} height={760} alt={`The form after this step. ${title(step)}. ${detail(step)}`} /> : null}
          <figcaption className="row">
            <button type="button" className="button primary" onClick={() => { if (at >= steps.length - 1) setAt(0); setPlaying(!playing); }}>{playing ? "Pause" : at >= steps.length - 1 ? "Play again" : "Play"}</button>
            <button type="button" className="button" disabled={at === 0} onClick={() => { setPlaying(false); setAt(at - 1); }}>Back</button>
            <button type="button" className="button" disabled={at >= steps.length - 1} onClick={() => { setPlaying(false); setAt(at + 1); }}>Next</button>
            <span className="note">Step {Math.min(at, steps.length - 1) + 1} of {steps.length}</span>
            <Badge kind="recorded" />
          </figcaption>
        </figure>
        <div className="stack">
          <h2>{recording.right === recording.of ? `All ${recording.of} known answers arrived` : `${recording.right} of ${recording.of} answers arrived`}</h2>
          <ol className="steps">
            {steps.map((s, i) => (
              <li key={i}>
                <button type="button" className={`step ${i === at ? "on" : ""}`} aria-current={i === at ? "step" : undefined} onClick={() => { setPlaying(false); setAt(i); }}>
                  <span className="time">{(s.ms / 1000).toFixed(2)} s</span><span>{title(s)}</span>
                  {detail(s) ? <span className="detail">{detail(s)}</span> : null}
                </button>
              </li>
            ))}
          </ol>
          {recording.approach === "assistant" ? recording.problems.map((p) => <p key={p} className="note">{p}</p>) : null}
        </div>
      </div>
      {recording.fields.length ? (
        <Scroll label="Every field">
          <table>
            <caption>Every field, what went in, and the record behind it.</caption>
            <thead><tr><th scope="col">Field</th><th scope="col">Entered</th><th scope="col">Why</th></tr></thead>
            <tbody>
              {recording.fields.map((f, i) => (
                <tr key={i}>
                  <td>{f.title}</td>
                  <td>{STATUS[f.status] ?? f.value}{f.refills ? <span className="note"> (filled {f.refills + 1} times)</span> : null}</td>
                  <td>{f.why} {f.quotes[0] ? <span className="quote">“{f.quotes[0].text}”</span> : null}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Scroll>
      ) : null}
    </div>
  );
}
