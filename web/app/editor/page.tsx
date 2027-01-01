import type { Metadata } from "next";
import { Editor, type Item } from "@/components/Editor";
import { Scroll } from "@/components/Scroll";
import { readJson } from "@/lib/data";
import { REPOSITORY } from "@/lib/site";
import type { Rate, Verdict } from "@/lib/types";

export const metadata: Metadata = { title: "Résumé editor", description: "A résumé line taken apart claim by claim, and stronger versions that add nothing the notes can't back up." };

type Way = "A" | "B" | "C" | "D" | "loop";
type Summary = { drafts: number; lines_served: Rate; new_details_each: number | null; seconds: { p50: number; p95: number }; typed_check_objects?: Rate; full_check_refuses?: Rate };
type Said = { verdict: Verdict; why: string };
type Saved = {
  lines: number; originals: { overstated_stopped: Rate; true_recognised: Rate }; conditions: Record<Way, string>; summary: Record<Way, Summary>;
  rows: { id: string; evidence: Record<string, string>; errors: string[]; loop: Omit<Item, "id" | "evidence">; drafts: { id: string; text: string; by: string[]; full?: Said }[] }[];
};

export default function EditorPage() {
  const { rows, summary, lines, originals, conditions } = readJson<Saved>("runs", "rewrite.json");
  const items: Item[] = rows.filter((r) => !r.errors.length && r.loop.versions.length).map((r) => ({ ...r.loop, id: r.id, evidence: r.evidence }));
  const invented = rows.flatMap((r) => r.drafts.filter((d) => d.by.includes("A") && d.full && d.full.verdict !== "supported"));
  const cell = (r?: Rate) => <td className="num">{r?.of ? `${r.count}/${r.of}` : "N/A"}</td>;
  return (
    <div className="stack-lg">
      <section className="stack">
        <h1>A stronger line you can still defend</h1>
        <p className="lede">First the line is taken apart, and each claim in it is looked up in your notes. Then it is written again from the notes, and each new version is checked as if a stranger had sent it. What fails is not offered.</p>
      </section>
      <Editor items={items} />
      <section className="stack">
        <h2>What does each safeguard cost?</h2>
        <p className="prose">
          The same model rewrote {lines} lines from a basic prompt and from a careful one. The basic one asks for a more impressive line, as people do, and does not mention the truth. Then the checks took drafts of the careful prompt away.
          They write nothing themselves, so a line can end up with no draft at all.
        </p>
        <p className="prose">
          {originals.overstated_stopped.of} of the lines said more than their notes before anybody rewrote them, and Proofline stopped {originals.overstated_stopped.count} of them. The other {originals.true_recognised.of} are true and weak. It recognised {originals.true_recognised.count} of those.
        </p>
        <Scroll label="Rewriting results">
          <table>
            <thead><tr><th scope="col">Way of rewriting</th><th scope="col" className="num">Drafts shown</th><th scope="col" className="num">Lines that got one</th><th scope="col" className="num">New details in each</th><th scope="col" className="num">Typed checks object to</th><th scope="col" className="num">Full check refuses</th><th scope="col" className="num">Median wait</th></tr></thead>
            <tbody>
              {(Object.keys(conditions) as Way[]).map((way) => {
                const s = summary[way];
                return (
                  <tr key={way} className={way === "loop" ? "main" : ""}>
                    <td>{conditions[way]}</td><td className="num">{s.drafts}</td>{cell(s.lines_served)}<td className="num">{s.new_details_each ?? "N/A"}</td>{cell(s.typed_check_objects)}{cell(s.full_check_refuses)}<td className="num">{s.seconds.p50.toFixed(1)} s</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Scroll>
        <p className="note">Proofline is the judge in this table, so it can’t show that Proofline is right. Whether a draft is true, reads well and is worth using is for people to say who don’t know where it came from. The <a href={`${REPOSITORY}/tree/main/review`}>blind sheet</a> is ready, and nobody has filled it in yet.</p>
        {invented.length ? (
          <details>
            <summary>Read the {invented.length} drafts of the basic prompt that the full check refused</summary>
            <ul className="stack" style={{ marginTop: 16 }}>{invented.map((d) => <li key={d.id} className="prose"><p className="doc">{d.text}</p><p className="note">{d.full!.why}</p></li>)}</ul>
          </details>
        ) : null}
      </section>
    </div>
  );
}
