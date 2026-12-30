"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Scroll } from "./Scroll";
import { Verdict } from "./Verdict";
import { BASE } from "@/lib/site";
import type { Verdict as Kind } from "@/lib/types";
import { phenomenon } from "@/lib/words";

type Answer = [Kind | "invalid", string, number];
type Line = { key: string; version: string; approach: string; label: string; trial: number; models: string[]; prompts: string[]; commit: string; created_at: string; rows: Record<string, Answer> };
type Set_ = { cases: { id: string; text: string; kind: string; label: Kind }[]; runs: Line[] };
const GROUPS = [["fixed", "Fixed", "Wrong on the left, right on the right"], ["regressed", "Got worse", "Right on the left, wrong on the right"], ["failing", "Still wrong", "Wrong in both"], ["same", "Still right", "Right in both"]] as const;
type Group = (typeof GROUPS)[number][0];

const name = (r: Line) => `${r.label} (${r.version}${r.trial > 1 ? `, repeat ${r.trial}` : ""})`;
const group = (left: boolean, right: boolean): Group => (left ? (right ? "same" : "regressed") : right ? "fixed" : "failing");

export function Compare({ splits, prompts, start }: { splits: { key: string; name: string; note: string }[]; prompts: Record<string, string>; start: Record<string, [string, string]> }) {
  const [split, setSplit] = useState(splits[0]!.key);
  const [data, setData] = useState<Set_ | null>(null);
  const [failed, setFailed] = useState(false);
  const [left, setLeft] = useState("");
  const [right, setRight] = useState("");
  const [shown, setShown] = useState<Group>("fixed");
  useEffect(() => {
    let current = true;
    setData(null); setFailed(false);
    fetch(`${BASE}/data/${split}.json`).then((r) => { if (!r.ok) throw new Error(); return r.json() as Promise<Set_>; }).then((found) => {
      if (!current) return;
      const has = (key: string) => found.runs.some((r) => r.key === key);
      const [a, b] = start[split] ?? ["", ""];
      setData(found);
      setLeft(has(a) ? a : found.runs[0]!.key); setRight(has(b) ? b : found.runs[found.runs.length - 1]!.key);
    }).catch(() => { if (current) setFailed(true); });
    return () => { current = false; };
  }, [split, start]);

  const a = data?.runs.find((r) => r.key === left), b = data?.runs.find((r) => r.key === right);
  const groups = useMemo(() => {
    const out: Record<Group, string[]> = { fixed: [], regressed: [], failing: [], same: [] };
    if (data && a && b) for (const c of data.cases) out[group(a.rows[c.id]?.[0] === c.label, b.rows[c.id]?.[0] === c.label)].push(c.id);
    return out;
  }, [data, a, b]);
  useEffect(() => { if (data && groups[shown].length === 0) setShown((["fixed", "regressed", "failing", "same"] as Group[]).find((g) => groups[g].length) ?? "same"); }, [data, groups, shown]);
  const byId = useMemo(() => new Map(data?.cases.map((c) => [c.id, c])), [data]);

  const pick = (value: string, set: (v: string) => void, label: string) => (
    <label className="field" style={{ minWidth: 0 }}>{label}
      <select value={value} onChange={(e) => set(e.target.value)}>{data?.runs.map((r) => <option key={r.key} value={r.key}>{name(r)}</option>)}</select>
    </label>
  );
  const score = (r: Line) => data!.cases.filter((c) => r.rows[c.id]?.[0] === c.label).length;
  const wrongly = (r: Line) => data!.cases.filter((c) => c.label !== "supported" && r.rows[c.id]?.[0] === "supported").length;
  const lies = data?.cases.filter((c) => c.label !== "supported").length ?? 0;
  return (
    <div className="stack-lg">
      <div className="stack">
        <div className="filters">
          <label className="field">Cases<select value={split} onChange={(e) => setSplit(e.target.value)}>{splits.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}</select></label>
          {data ? pick(left, setLeft, "Before") : null}
          {data ? pick(right, setRight, "After") : null}
        </div>
        <p className="note">{splits.find((s) => s.key === split)?.note}</p>
      </div>
      {failed ? <p>These results could not be loaded. Check your connection and pick the set again.</p> : !data || !a || !b ? <p className="note">Loading the results …</p> : (
        <>
          <Scroll label="The two runs">
            <table>
              <caption>The same {data.cases.length} cases, answered by both.</caption>
              <thead><tr><th scope="col">System</th><th scope="col" className="num">Right verdict</th><th scope="col" className="num">False approved</th><th scope="col">Models</th><th scope="col">Commit</th></tr></thead>
              <tbody>{[a, b].map((r, i) => <tr key={i}><td>{name(r)}</td><td className="num">{score(r)}/{data.cases.length}</td><td className="num">{wrongly(r)}/{lies}</td><td>{r.models.join(", ").replaceAll("ollama/", "") || "none"}</td><td className="mono">{r.commit}</td></tr>)}</tbody>
            </table>
          </Scroll>
          <div className="stack">
            <div className="chips" role="group" aria-label="What changed">
              {GROUPS.map(([key, label, help]) => <button key={key} type="button" className="chip" title={help} aria-pressed={shown === key} disabled={!groups[key].length} onClick={() => setShown(key)}>{label}: {groups[key].length}</button>)}
            </div>
            <div className="cases">
              {groups[shown].map((id) => {
                const c = byId.get(id)!;
                return (
                  <div key={id} className="case" style={{ gridTemplateColumns: "minmax(0, 1fr)" }}>
                    <Link className="case-text" href={`/evidence/${id}/`} style={{ color: "inherit", textDecoration: "none" }}>{c.text}</Link>
                    <span className="case-meta"><span>{phenomenon(c.kind)}</span><span>Should be: <Verdict value={c.label} /></span></span>
                    <div className="columns" style={{ marginTop: 8 }}>
                      {[a, b].map((r, i) => <div key={i}><p className="note">{i ? "After" : "Before"}</p><Verdict value={r.rows[id]?.[0] ?? "invalid"} /><p style={{ color: "var(--ink-2)", fontSize: 14.5, marginTop: 4 }}>{r.rows[id]?.[1] || "No explanation: this approach only looks at whether a citation exists."}</p></div>)}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
          <section className="stack">
            <h2>The prompts behind them</h2>
            <div className="columns">{[a, b].map((r, i) => (
              <div key={i} className="stack"><h3>{name(r)}</h3>
                {r.prompts.length ? r.prompts.map((p) => <details key={p} className="panel"><summary className="mono">{p}</summary><pre style={{ whiteSpace: "pre-wrap", fontFamily: "var(--mono)", fontSize: 13, margin: "14px 0 0" }}>{prompts[p.split("@")[0]!] ?? "This prompt is no longer in the repository."}</pre></details>) : <p className="note">No prompt. This approach uses no language model.</p>}
              </div>
            ))}</div>
          </section>
        </>
      )}
    </div>
  );
}
