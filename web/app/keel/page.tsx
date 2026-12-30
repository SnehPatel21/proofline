import type { Metadata } from "next";
import { Scroll } from "@/components/Scroll";
import { ToolCalls, type Plan, type Question } from "@/components/ToolCalls";
import { Verdict } from "@/components/Verdict";
import { readJson } from "@/lib/data";
import type { Rate, Verdict as Kind } from "@/lib/types";

export const metadata: Metadata = { title: "Plant tools", description: "Tool calls from a plant assistant, scored part by part: tool, equipment, measurement, time range and the final sentence." };

type Saved = Plan & { id: string; group: string; change: string; question: string };
type Answer = { question: string; result: string; truth: number | null; unit: string; trial: number; sentence: string; true: boolean; verdict: Kind; error: string | null };
type Keel = {
  cases: number; trials: number; keel_revision: string; models: string[]; v2: Record<"model" | "bound", Record<string, Rate>>; v2_unstable_cases: string[]; rows: Record<"model" | "bound", Saved[]>;
  answers: Answer[]; answer_summary: { sentences: number; no_sentence: number; distinct_questions: number; false_sentences: number; false_caught: Rate; true_kept: Rate };
};
type Fixture = { cases: { id: string; tool?: string; args?: Question["args"]; clarify?: string[]; any_of?: Question["options"] }[] };

const PARTS = [["tool", "The right tool"], ["schema", "Arguments the tool accepts"], ["asset", "The right equipment"], ["parameter", "The right measurement"], ["time", "The right time range"],
  ["other", "The right filters"], ["clarified", "Asked when the request was unclear"], ["ready", "Everything right"]] as const;

export default function KeelPage() {
  const data = readJson<Keel>("runs", "keel.json");
  const fixture = new Map(readJson<Fixture>("evals", "keel", "tool-selection-v2.json").cases.map((c) => [c.id, c]));
  const bound = new Map(data.rows.bound.map((r) => [r.id, r]));
  const questions: Question[] = data.rows.model.map((m) => {
    const c = fixture.get(m.id)!;
    return { id: m.id, group: m.group, change: m.change, question: m.question, tool: c.tool, args: c.args ?? {}, options: c.any_of ?? {}, clarify: c.clarify ?? [], model: m, bound: bound.get(m.id)! };
  });
  const cell = (r: Rate) => <td className="num">{r.of ? `${r.count}/${r.of}` : "N/A"}</td>;
  const wrong = [...new Map(data.answers.filter((a) => a.sentence && !a.true).map((a) => [a.sentence, a])).values()];
  const s = data.answer_summary;
  return (
    <div className="stack-lg">
      <section className="stack">
        <h1>A right tool can hide a wrong boiler</h1>
        <p className="lede">Every tool call from the plant assistant is scored part by part. The model proposes, code checks each part against the request, and whatever nobody can settle becomes a question.</p>
        <p className="note">The plant is invented. The tools and their rules come from Keel, an open-source plant logbook, and nothing here runs against a real plant.</p>
      </section>
      <section className="panel" aria-label="Tool calls question by question"><ToolCalls questions={questions} /></section>
      <section className="stack">
        <h2>Which part goes wrong?</h2>
        <Scroll label="Results by part of the call">
          <table className="narrow">
            <caption>{data.cases} questions, {data.trials === 1 ? "one run" : `the first of ${data.trials} runs`}. A part a question doesn’t test is left out of its count. {data.v2_unstable_cases.length ? `The model changed its call between runs on ${data.v2_unstable_cases.length} of them.` : ""}</caption>
            <thead><tr><th scope="col">Part</th><th scope="col" className="num">Language model alone</th><th scope="col" className="num">With Proofline</th></tr></thead>
            <tbody>{PARTS.map(([key, title]) => <tr key={key} className={key === "ready" ? "main" : ""}><td>{title}</td>{cell(data.v2.model[key]!)}{cell(data.v2.bound[key]!)}</tr>)}</tbody>
          </table>
        </Scroll>
        <p className="note">The checks and these questions share an author, so read the second column as “handles the traps it was built for”.</p>
      </section>
      <section className="stack">
        <h2>The call was right. Is the sentence?</h2>
        <p className="prose">
          The model then wrote {s.sentences} answers from correct tool results, over {s.distinct_questions} different questions. {s.false_sentences} of them were false.
          Proofline stopped {s.false_caught.count} of those {s.false_caught.of}, and let {s.true_kept.count} of the {s.true_kept.of} true ones through.
        </p>
        {wrong.length ? (
          <Scroll label="False sentences the model wrote">
            <table>
              <thead><tr><th scope="col">The tool returned</th><th scope="col">The model wrote</th><th scope="col">Correct answer</th><th scope="col">Proofline said</th></tr></thead>
              <tbody>
                {wrong.map((a) => (
                  <tr key={a.sentence}>
                    <td className="doc">{a.result.replaceAll("Tool result: ", "")}</td><td className="doc">{a.sentence}</td>
                    <td>{a.truth === null ? "There is no value" : `${a.truth} ${a.unit}`}</td><td><Verdict value={a.verdict} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Scroll>
        ) : null}
      </section>
    </div>
  );
}
