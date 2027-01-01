import Link from "next/link";
import { GuessFirst } from "@/components/GuessFirst";
import { Mistakes, type Answers, type Story } from "@/components/Mistakes";
import { Results, type Board, type Line } from "@/components/Results";
import { Scroll } from "@/components/Scroll";
import { allCases, allRuns, CURRENT, currentRow, newest, readJson, run, SPLITS, VERSIONS } from "@/lib/data";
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

type Told = { id: string; tab: string; title: string; asked: string; form?: string; browser?: string };
type Filled = { form: string; browser: string; approach: "assistant" | "naive"; steps: { frame?: string }[]; score: { correct: number; answerable: number }; outcomes: Record<string, { title: string; status: string; value: string }> };

/** The three stories of the first screen. The one about the browser is a recording, so its pictures and counts come from the run file. */
function stories(): Story[] {
  const { results } = readJson<{ results: Filled[] }>("runs", "forms.json");
  return readJson<{ stories: Told[] }>("web", "content", "front.json").stories.map(({ form, browser, ...story }) => {
    if (!form) return story as Story;
    const [script, proofline] = (["naive", "assistant"] as const).map((who) => results.find((r) => r.form === form && r.browser === browser && r.approach === who));
    const film = (r: Filled) => ({ frame: r.steps.findLast((s) => s.frame)!.frame!, right: r.score.correct, of: r.score.answerable });
    return { ...story, script: film(script!), proofline: film(proofline!), read_back: Object.values(proofline!.outcomes).filter((f) => f.status === "filled").map(({ title, value }) => ({ title, value })) };
  });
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
      <Mistakes stories={stories()} answers={readJson<{ rows: Answers }>("web", "content", "front-results.json").rows} />
      <section className="stack">
        <h2>Would you have caught it?</h2>
        <p className="prose">Decide for yourself before you see what Proofline said. You also see where it was wrong.</p>
        <div className="panel" role="group" aria-label="Guess before the machine does"><GuessFirst items={guesses} /></div>
      </section>
      <section className="stack">
        <h2>How well does it work?</h2>
        <p className="prose">Not well enough to work alone. On 419 claims that were new to it, version 0.4 approved 21 of the 208 false ones and kept 192 of the 211 true ones. It fixes what a reviewer had broken, but on new lines it reads no better than version 0.3. The checks help where they know the subject: of 153 false claims about résumés and a plant, 4 got through with them and 12 with the grounding model alone. On claims about Wikipedia they stop no more false ones.</p>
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
