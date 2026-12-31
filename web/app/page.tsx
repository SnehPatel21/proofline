import Link from "next/link";
import { GuessFirst } from "@/components/GuessFirst";
import { Results, type Board, type Line } from "@/components/Results";
import { Scroll } from "@/components/Scroll";
import { allCases, allRuns, CURRENT, currentRow, newest, run, SPLITS, VERSIONS } from "@/lib/data";
import type { Run } from "@/lib/types";
import { phenomenon } from "@/lib/words";

/** The first is the example from the task. Each of the others got a wrong verdict from at least one version, and the fourth still does. */
const FRONT_PAGE = [
  "c-c57deb543b", // 14 months and an internship told as two years
  "c-4161a1bbea", // two facts joined into one: learned Rust, rewrote a parser
  "c-30f7cb7ad7", // Omar wrote the backend
  "c-f43cc914a2", // 48 seconds told as under half a minute
  "c-17050fa13c", // fell by 25%, or to 25%
  "c-48d346864c", // co-wrote, and says so
];

const SYSTEMS: { version: string; approach: string; name: string; main?: boolean }[] = [
  ...VERSIONS.map((version) => ({ version, approach: "C", name: `Proofline ${version}`, main: version === CURRENT })),
  { version: CURRENT, approach: "C-reader-only", name: "Grounding model alone (8B)" },
  { version: CURRENT, approach: "C-rules-only", name: "Typed checks alone" },
  { version: CURRENT, approach: "C-general-reader", name: "Proofline with a general 4B model" },
  { version: CURRENT, approach: "B", name: "One careful prompt (4B model)" },
  { version: CURRENT, approach: "A", name: "Citation exists" },
];

function line(first: Run, name: string, main?: boolean): Line {
  const repeats = allRuns().filter((r) => r.version === first.version && r.split === first.split && r.approach === first.approach);
  const s = first.score;
  return {
    key: `${first.version}-${first.approach}`, name, main, correct: s.correct, unsafe: s.false_approvals, kept: s.supported_retained, pairs: s.pairs_correct, invalid: s.invalid_responses,
    p50: s.latency_ms.p50, p95: s.latency_ms.p95, tokens: s.tokens.prompt + s.tokens.completion, cases: s.cases, trials: repeats.length,
    stable: repeats.length > 1 ? repeats.map((r) => r.score.correct.count).join(", ") : "one run",
  };
}

export default function Home() {
  const boards: Board[] = SPLITS.map(({ key, name, note }) => ({
    key, name, note,
    lines: SYSTEMS.flatMap((s) => {
      const found = ["A", "B"].includes(s.approach) ? newest(key, s.approach) : run(s.version, key, s.approach);      // these two have not changed since the first version
      return found ? [line(found, s.name, s.main)] : [];
    }),
  })).filter((b) => b.lines.length > 1);
  const guesses = FRONT_PAGE.map((id) => {
    const item = allCases().get(id), found = currentRow(id);
    if (!item || !found) throw new Error(`The front page shows ${id}, but there is no such case or no run of it.`);
    return { item, row: found.row, pair: item.pair ? allCases().get(item.pair) : undefined };
  });
  const current = newest(boards[0]!.key, "C")!;
  const kinds = Object.entries(current.score.by_phenomenon).sort((a, b) => (a[1].rate ?? 0) - (b[1].rate ?? 0) || b[1].of - a[1].of);
  return (
    <div className="stack-lg">
      <section className="stack">
        <h1>Can an AI prove that everything it says is supported by the evidence?</h1>
        <p className="lede">Proofline checks each claim and each tool call against its sources. It approves only what it can point to. Try it yourself before you see what it said.</p>
      </section>
      <section className="panel" aria-label="Guess before the machine does"><GuessFirst items={guesses} /></section>
      <section className="stack">
        <h2>How well does it work?</h2>
        <p className="prose">Not well enough to work alone. It approved none of the 41 false claims in the newest pairs, and it refused 5 of the 39 true ones. Version 0.3 fixed the examples it was built with, but on new lines it is no better than version 0.2. On new résumé lines the grounding model alone does as well as the whole system. For plant tools the checks around it decide the result.</p>
        <Results boards={boards} />
        <p className="note">Everything runs on one desktop graphics card with open models, so 100 checks cost nothing in fees. <Link href="/compare/">Compare any two runs case by case</Link>, or read <Link href="/failures/">what went wrong and why</Link>.</p>
      </section>
      <section className="stack">
        <h2>Which kinds of mistake does it catch?</h2>
        <Scroll label="Results by kind of mistake">
          <table className="narrow">
            <caption>Proofline {current.version}, {boards[0]!.name.toLowerCase()}. The weakest kinds come first.</caption>
            <thead><tr><th scope="col">Kind</th><th scope="col" className="num">Right verdict</th></tr></thead>
            <tbody>{kinds.map(([kind, r]) => <tr key={kind}><td>{phenomenon(kind)}</td><td className="num">{r.count}/{r.of}</td></tr>)}</tbody>
          </table>
        </Scroll>
      </section>
    </div>
  );
}
