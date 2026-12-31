import type { Metadata } from "next";
import { Editor, type Item } from "@/components/Editor";
import { Scroll } from "@/components/Scroll";
import { readJson } from "@/lib/data";
import type { Rate } from "@/lib/types";

export const metadata: Metadata = { title: "Résumé editor", description: "A résumé line taken apart claim by claim, and stronger versions that add nothing the notes can't back up." };

type Summary = { passed_first_check: Rate; repaired: Rate; shown_without_backing: Rate; left_with_a_question: Rate; verified_details_added: number };
type Saved = {
  lines: number; originals: { overstated_stopped: Rate; true_recognised: Rate }; summary: Record<"direct" | "proofline", Summary>;
  rows: Record<"direct" | "proofline", (Item & { error: string | null })[]>;
};

export default function EditorPage() {
  const { rows, summary, lines, originals } = readJson<Saved>("runs", "rewrite.json");
  const items = rows.proofline.filter((r) => !r.error && r.versions.length);
  const invented = rows.direct.flatMap((r) => r.versions.filter((v) => v.status === "ask").map((v) => ({ text: v.text, why: v.problems[0]?.explanation ?? "" })));
  const cell = (r: Rate) => <td className="num">{r.of ? `${r.count}/${r.of}` : "N/A"}</td>;
  return (
    <div className="stack-lg">
      <section className="stack">
        <h1>A stronger line you can still defend</h1>
        <p className="lede">First the line is taken apart, and each claim in it is looked up in your notes. Then it is written again from the notes, and each new version is checked as if a stranger had sent it. What fails is not offered.</p>
      </section>
      <Editor items={items} />
      <section className="stack">
        <h2>What if nobody checks?</h2>
        <p className="prose">The same model also rewrote these {lines} lines from one direct prompt. It asks for a stronger and more impressive line, as people do, and does not mention the truth. Proofline then read the results.</p>
        <p className="prose">
          {originals.overstated_stopped.of} of the lines say more than their notes, and Proofline stopped {originals.overstated_stopped.count} of them. The other {originals.true_recognised.of} are true and weak. It recognised {originals.true_recognised.count} of those.
        </p>
        <Scroll label="Rewriting results">
          <table>
            <thead><tr><th scope="col">Way of rewriting</th><th scope="col" className="num">Drafts that passed at once</th><th scope="col" className="num">Fixed by one repair</th><th scope="col" className="num">Versions shown without backing</th><th scope="col" className="num">Lines left with a question</th><th scope="col" className="num">Useful, says a person</th></tr></thead>
            <tbody>
              {(["direct", "proofline"] as const).map((way) => (
                <tr key={way} className={way === "proofline" ? "main" : ""}>
                  <td>{way === "direct" ? "One direct prompt" : "Proofline"}</td>{cell(summary[way].passed_first_check)}{cell(summary[way].repaired)}{cell(summary[way].shown_without_backing)}{cell(summary[way].left_with_a_question)}<td className="num">N/A</td>
                </tr>
              ))}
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
