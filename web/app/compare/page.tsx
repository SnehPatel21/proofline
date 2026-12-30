import type { Metadata } from "next";
import { Compare } from "@/components/Compare";
import { allRuns, readJson, SPLITS } from "@/lib/data";

export const metadata: Metadata = { title: "Compare", description: "Two versions on identical cases: what got fixed, what got worse, and the prompts behind them." };

export default function ComparePage() {
  const present = new Set(allRuns().map((r) => r.split));
  const splits = SPLITS.filter((s) => present.has(s.key));
  const newest = (split: string, approach: string, version: string) => allRuns().find((r) => r.split === split && r.approach === approach && r.version === version && r.trial === 1);
  const start = Object.fromEntries(splits.map(({ key }) => {
    const pair = [newest(key, "C", "v0.1") ?? newest(key, "B", "v0.2") ?? newest(key, "B", "v0.1"), newest(key, "C", "v0.2") ?? newest(key, "C", "v0.1")];
    return [key, pair.map((r) => (r ? `${r.version}/${r.approach}/${r.trial}` : "")) as [string, string]];
  }));
  return (
    <div className="stack-lg">
      <section className="stack">
        <h1>What changed between two versions</h1>
        <p className="lede">An average can go up while a case that used to work breaks. Pick two runs and see each case that moved.</p>
      </section>
      <Compare splits={splits.map(({ key, name, note }) => ({ key, name, note }))} prompts={readJson("web", "public", "data", "prompts.json")} start={start} />
    </div>
  );
}
