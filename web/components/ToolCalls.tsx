"use client";

import { useState } from "react";
import { Badge } from "./Badge";
import { Scroll } from "./Scroll";
import { Verdict } from "./Verdict";
import type { ToolCall } from "@/lib/types";

type Value = string | number | boolean | null | undefined;
export type Plan = { call: ToolCall | null; ask: string[]; why: Record<string, string>; unverified: string[]; error: string | null; score: { ready: boolean | null; failure: string } };
export type Question = { id: string; group: string; change: string; question: string; tool?: string; args: Record<string, Value>; options: Record<string, Value[]>; clarify: string[]; model: Plan; bound: Plan };

const SLOT: Record<string, string> = {
  tool: "Tool", asset_code: "Equipment", parameter_code: "Measurement", from: "From", to: "To", granularity: "Granularity", breach_level: "Breach level", minimum_late_minutes: "Minimum delay",
  period_a_from: "First period from", period_a_to: "First period to", period_b_from: "Second period from", period_b_to: "Second period to", limit: "Row limit", unspecified: "The request",
};
const name = (slot: string) => SLOT[slot] ?? slot.replaceAll("_", " ");
const sameTime = (a: Value, b: Value) => typeof a === "string" && typeof b === "string" && /^\d{4}-\d\d-\d\dT/.test(a) && Date.parse(a) === Date.parse(b);

function Cell({ value, right }: { value: Value; right: boolean }) {
  if (value === undefined) return right ? <span className="note">not set</span> : <Verdict value="contradicted" label="left out" />;
  return <span className="slot"><code>{String(value)}</code>{right ? null : <Verdict value="contradicted" label="wrong" />}</span>;
}

function Outcome({ plan }: { plan: Plan }) {
  if (plan.error) return <Verdict value="invalid" />;
  return plan.score.ready ? <Verdict value="supported" label={plan.call ? "Right call" : "Right to ask"} /> : <Verdict value="contradicted" label={plan.call ? "Wrong call" : "Asked for no reason"} />;
}

export function ToolCalls({ questions }: { questions: Question[] }) {
  const missed = questions.filter((q) => !q.model.score.ready);
  const [only, setOnly] = useState(missed.length > 0);
  const [id, setId] = useState((missed[0] ?? questions[0]!).id);
  const list = only ? missed : questions;
  const q = questions.find((x) => x.id === id)!;
  const slots = ["tool", ...new Set([...Object.keys(q.args), ...Object.keys(q.model.call?.args ?? {}), ...Object.keys(q.bound.call?.args ?? {})])];
  const wanted = (slot: string): Value => (slot === "tool" ? q.tool : q.args[slot]);
  const given = (plan: Plan, slot: string): Value => (slot === "tool" ? plan.call?.tool : (plan.call?.args[slot] as Value));
  const right = (plan: Plan, slot: string) => {
    const got = given(plan, slot);
    return slot === "limit" || [wanted(slot), ...(q.options[slot] ?? [])].some((w) => w === got || sameTime(w, got));
  };
  const asks = (plan: Plan) => plan.ask.map((slot) => `${name(slot)}: ${plan.why[slot] ?? "not settled by the request."}`);
  return (
    <div className="stack">
      <div className="filters">
        <label className="field">Question
          <select value={id} onChange={(e) => setId(e.target.value)} style={{ maxWidth: "min(100%, 640px)" }}>
            {list.map((x) => <option key={x.id} value={x.id}>{x.question}</option>)}
          </select>
        </label>
        <div className="chips" role="group" aria-label="Which questions">
          <button type="button" className="chip" aria-pressed={only} disabled={!missed.length} onClick={() => { setOnly(true); if (!missed.some((x) => x.id === id) && missed[0]) setId(missed[0].id); }}>Where the model alone failed ({missed.length})</button>
          <button type="button" className="chip" aria-pressed={!only} onClick={() => setOnly(false)}>All {questions.length}</button>
        </div>
      </div>
      <p className="doc" style={{ fontSize: 21, lineHeight: 1.4 }}>“{q.question}”</p>
      <p><Badge kind="recorded" /></p>
      <Scroll label="The call, part by part" live>
        <table className="calls">
          <thead><tr><th scope="col">Part</th><th scope="col">Language model alone</th><th scope="col">With Proofline</th><th scope="col">Expected</th></tr></thead>
          <tbody>
            {q.model.call || q.bound.call || q.tool ? slots.map((slot) => (
              <tr key={slot}>
                <th scope="row">{name(slot)}</th>
                {[q.model, q.bound].map((plan, i) => <td key={i}>{plan.call ? <Cell value={given(plan, slot)} right={right(plan, slot)} /> : slot === "tool" ? <span>No call</span> : null}</td>)}
                <td>{wanted(slot) === undefined ? (slot === "tool" ? "No call" : <span className="note">not set</span>) : <code>{String(wanted(slot))}</code>}</td>
              </tr>
            )) : null}
            <tr>
              <th scope="row">Outcome</th>
              {[q.model, q.bound].map((plan, i) => <td key={i}><Outcome plan={plan} />{asks(plan).map((line) => <p key={line} className="note">{line}</p>)}</td>)}
              <td>{q.clarify.length ? `Ask about: ${q.clarify.map((s) => name(s).toLowerCase()).join(", ")}` : "Make the call"}</td>
            </tr>
          </tbody>
        </table>
      </Scroll>
      {q.bound.unverified.length ? <p className="note">The request doesn’t settle {q.bound.unverified.map((s) => name(s).toLowerCase()).join(" or ")}, so the model’s choice was kept and marked as unverified.</p> : null}
    </div>
  );
}

