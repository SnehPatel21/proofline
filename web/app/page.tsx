import Link from "next/link";
import { GuessFirst } from "@/components/GuessFirst";
import { Results, type Board, type Line } from "@/components/Results";
import { Scroll } from "@/components/Scroll";
import { allCases, allRuns, currentRow, run, SPLITS } from "@/lib/data";
import type { Run } from "@/lib/types";
import { phenomenon } from "@/lib/words";

/** Chosen because each one fooled at least one of the systems compared here. The third still fools the current one. */
const FRONT_PAGE = [
  "c-30f7cb7ad7", // Omar wrote the backend
  "c-17050fa13c", // fell by 25%, or to 25%
  "c-615fc30e8e", // a job advert asks for three years
  "c-116cb25a6a", // an estimate told as a result
  "c-48d346864c", // co-wrote, and says so
];

const SYSTEMS: { version: string; approach: string; name: string; main?: boolean }[] = [
  { version: "v0.2", approach: "C", name: "Proofline v0.2", main: true },
  { version: "v0.1", approach: "C", name: "Proofline v0.1" },
  { version: "v0.2", approach: "C-reader-only", name: "Grounding model alone (8B)" },
  { version: "v0.2", approach: "C-rules-only", name: "Typed checks alone" },
  { version: "v0.2", approach: "C-general-reader", name: "Proofline with a general 4B model" },
  { version: "v0.2", approach: "B", name: "One careful prompt (4B model)" },
  { version: "v0.2", approach: "A", name: "Citation exists" },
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
      const found = run(s.version, key, s.approach) ?? run("v0.1", key, s.approach);
      return found && (found.version === s.version || ["A", "B"].includes(s.approach)) ? [line(found, s.name, s.main)] : [];
    }),
  })).filter((b) => b.lines.length > 1);
  const guesses = FRONT_PAGE.map((id) => {
    const item = allCases().get(id), found = currentRow(id);
    if (!item || !found) throw new Error(`The front page shows ${id}, but there is no such case or no run of it.`);
    return { item, row: found.row, pair: item.pair ? allCases().get(item.pair) : undefined };
  });
  const current = run("v0.2", boards[0]!.key, "C") ?? run("v0.1", boards[0]!.key, "C")!;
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
        <p className="prose">Much better than version 0.1, and not well enough to work alone. Most of the gain comes from the grounding model: on claims by other people, it does as well without the checks. Version 0.2 misses its targets, which were both halves right in 85% of the pairs, 90% of true claims kept, and no false approval.</p>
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
