"use client";

import { useState } from "react";
import { Bars, type Bar } from "./Bars";
import { Scroll } from "./Scroll";
import type { Rate } from "@/lib/types";

export type Line = {
  key: string; name: string; main?: boolean;
  correct: Rate; unsafe: Rate; kept: Rate; pairs: Rate; invalid: Rate; p50: number | null; p95: number | null; tokens: number; cases: number; trials: number; stable: string;
};
export type Board = { key: string; name: string; note: string; lines: Line[] };

const share = (r: Rate) => (r.rate === null ? "N/A" : `${r.count}/${r.of}`);
const seconds = (ms: number | null) => (ms === null ? "N/A" : ms < 100 ? "< 0.1 s" : `${(ms / 1000).toFixed(1)} s`);

export function Results({ boards }: { boards: Board[] }) {
  const [chosen, setChosen] = useState(boards[0]!.key);
  const board = boards.find((b) => b.key === chosen) ?? boards[0]!;
  const bars = (pick: (l: Line) => Rate): Bar[] => board.lines.map((l) => ({ key: l.key, name: l.name, rate: pick(l), main: l.main }));
  return (
    <section className="stack" aria-label="Results by system">
      <div className="filters">
        <label className="field">Cases
          <select value={board.key} onChange={(e) => setChosen(e.target.value)}>
            {boards.map((b) => <option key={b.key} value={b.key}>{b.name}</option>)}
          </select>
        </label>
        <p className="note">{board.note}</p>
      </div>
      <div className="columns">
        <figure className="panel stack">
          <figcaption><h3>False claims it approved</h3><p className="note">Lower is better. One wrong approval is worse than ten questions.</p></figcaption>
          <Bars bars={bars((l) => l.unsafe)} label="False claims approved" />
        </figure>
        <figure className="panel stack">
          <figcaption><h3>True claims it kept</h3><p className="note">Higher is better. Refusing everything would score zero here.</p></figcaption>
          <Bars bars={bars((l) => l.kept)} label="True claims kept" />
        </figure>
      </div>
      <p className="note">The whiskers show 95% intervals. All figures come from the first of the repeats, except in the last column.</p>
      <Scroll label="All figures">
        <table>
          <thead><tr><th scope="col">System</th><th scope="col" className="num">Right verdict</th><th scope="col" className="num">False approved</th><th scope="col" className="num">True kept</th>
            <th scope="col" className="num">Both halves of a pair</th><th scope="col" className="num">No usable answer</th><th scope="col" className="num">Median time</th><th scope="col" className="num">95th percentile</th>
            <th scope="col" className="num">Tokens per 100</th><th scope="col">Right in each repeat</th></tr></thead>
          <tbody>
            {board.lines.map((l) => (
              <tr key={l.key} className={l.main ? "main" : ""}>
                <td>{l.name}</td><td className="num">{share(l.correct)}</td><td className="num">{share(l.unsafe)}</td><td className="num">{share(l.kept)}</td><td className="num">{share(l.pairs)}</td>
                <td className="num">{share(l.invalid)}</td><td className="num">{seconds(l.p50)}</td><td className="num">{seconds(l.p95)}</td>
                <td className="num">{l.tokens ? Math.round((l.tokens / l.cases) * 100).toLocaleString("en-GB") : "0"}</td><td className="num" style={{ textAlign: "left" }}>{l.stable}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Scroll>
    </section>
  );
}
