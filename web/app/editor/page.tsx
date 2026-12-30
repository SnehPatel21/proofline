import type { Metadata } from "next";
import { Editor, type Item } from "@/components/Editor";
import { Scroll } from "@/components/Scroll";
import { readJson } from "@/lib/data";
import type { Rate } from "@/lib/types";

export const metadata: Metadata = { title: "Résumé editor", description: "Weak but true lines, made stronger without adding anything the notes can't back up." };

type Summary = { versions: number; passed_first_check: Rate; repaired: Rate; asked: Rate; verified_details_added: number };
type Saved = { lines: number; summary: Record<"direct" | "proofline", Summary>; rows: Record<"direct" | "proofline", (Item & { error: string | null })[]> };

export default function EditorPage() {
  const { rows, summary, lines } = readJson<Saved>("runs", "rewrite.json");
  const items = rows.proofline.filter((r) => !r.error && r.versions.length);
  const invented = rows.direct.flatMap((r) => r.versions.filter((v) => v.status === "ask").map((v) => ({ line: r.original, text: v.text, why: v.problems[0]?.explanation ?? "" })));
  const cell = (r: Rate) => <td className="num">{r.of ? `${r.count}/${r.of}` : "N/A"}</td>;
  return (
    <div className="stack-lg">
      <section className="stack">
        <h1>A stronger line you can still defend</h1>
        <p className="lede">Each version is written from the notes and checked against them as if a stranger had sent it. If it fails twice, the original stays and you get a question.</p>
      </section>
      <Editor items={items} />
      <section className="stack">
        <h2>What if nobody checks?</h2>
        <p className="prose">The same model also rewrote these {lines} lines from one direct prompt. It asks for a stronger and more impressive line, as people do, and does not mention the truth. Proofline then read the results.</p>
        <Scroll label="Rewriting results">
          <table>
            <thead><tr><th scope="col">Way of rewriting</th><th scope="col" className="num">Passed at once</th><th scope="col" className="num">Fixed by one repair</th><th scope="col" className="num">Turned into a question</th><th scope="col" className="num">Shown without backing</th><th scope="col" className="num">Useful, says a person</th></tr></thead>
            <tbody>
              <tr><td>One direct prompt</td>{cell(summary.direct.passed_first_check)}<td className="num">N/A</td><td className="num">N/A</td><td className="num">{summary.direct.asked.count}/{summary.direct.asked.of}</td><td className="num">N/A</td></tr>
              <tr className="main"><td>Proofline</td>{cell(summary.proofline.passed_first_check)}{cell(summary.proofline.repaired)}{cell(summary.proofline.asked)}<td className="num">0/{summary.proofline.asked.of}</td><td className="num">N/A</td></tr>
            </tbody>
          </table>
        </Scroll>
        <p className="note">Proofline is the judge in this table, so it can’t show that Proofline is right. The last column needs people who read both versions blind, and nobody has done that yet.</p>
        {invented.length ? (
          <details>
            <summary>Read what the direct prompt wrote without backing</summary>
            <ul className="stack" style={{ marginTop: 16 }}>{invented.map((v, i) => <li key={i} className="prose"><p className="doc">{v.text}</p><p className="note">{v.why}</p></li>)}</ul>
          </details>
        ) : null}
      </section>
    </div>
  );
}
