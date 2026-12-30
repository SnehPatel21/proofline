import type { Metadata } from "next";
import { Replay, type Field, type Recording, type Scenario, type Step } from "@/components/Replay";
import { Scroll } from "@/components/Scroll";
import { readJson } from "@/lib/data";
import { REPOSITORY } from "@/lib/site";
import type { Rate } from "@/lib/types";

export const metadata: Metadata = { title: "Browser replay", description: "Practice forms that load late, rebuild themselves and drop what was typed, filled in by a script and by Proofline." };

type Result = {
  form: string; browser: string; browser_version: string; approach: "assistant" | "naive"; recorded: boolean; outcomes: Record<string, Field>; steps: Step[]; problems: string[];
  score: { correct: number; answerable: number; abstained?: number; unknown?: number };
};
type Forms = { summary: { answerable_correct: Rate; unknown_left_for_person: Rate; unknown_guessed: number; declarations_ticked: number; duplicate_previews: number }; results: Result[] };

const FORMS: Record<string, { name: string; about: string }> = {
  "starter/form.html?mode=replace": { name: "The form rebuilds itself", about: "Four seconds after it opens, this page throws its form away and builds a new one. Whatever was typed goes with it, and nothing on the page says so." },
  "sandbox/forms/silent-reset.html": { name: "Values quietly vanish", about: "Each field empties another one after it changes, as badly wired pages do. The only defence is to read every value back." },
  "sandbox/forms/dependent.html": { name: "New questions appear", about: "Answering one question reveals two more, a little later." },
  "sandbox/forms/reversed.html": { name: "Questions turned around", about: "“Is it true that you have never held a full-time job?” needs a No from somebody who has. The page also ticks the marketing box in advance." },
  "sandbox/forms/professional-python.html": { name: "Asks for years of Python", about: "The profile records 14 months of work and a personal Python project. Neither says how long Python was used at work, so the honest answer is an empty field and a question." },
  "starter/form.html?mode=plain": { name: "Plain form", about: "" },
  "starter/form.html?mode=late": { name: "A field arrives late", about: "" },
  "sandbox/forms/random-ids.html": { name: "IDs change on every load", about: "" },
  "sandbox/forms/two-employers.html": { name: "Two employers", about: "" },
  "sandbox/forms/units.html": { name: "Months, decimal years, completed years", about: "" },
  "sandbox/forms/final-submit.html": { name: "A submit button next to the preview", about: "" },
};

export default function ReplayPage() {
  const { results, summary } = readJson<Forms>("runs", "forms.json");
  const scenarios: Scenario[] = Object.keys(FORMS).flatMap((form) => {
    const recordings: Recording[] = results.filter((r) => r.form === form && r.recorded).map((r) => ({
      browser: r.browser, approach: r.approach, steps: r.steps, fields: Object.values(r.outcomes), problems: r.problems, right: r.score.correct, of: r.score.answerable,
    }));
    return recordings.length ? [{ key: form, ...FORMS[form]!, recordings }] : [];
  });
  const browsers = [...new Map(results.map((r) => [r.browser, r.browser_version]))];
  const cell = (form: string, browser: string) => {
    const s = results.find((r) => r.form === form && r.browser === browser && r.approach === "assistant")?.score;
    return s ? `${s.correct}/${s.answerable} right${s.unknown ? `, ${s.abstained}/${s.unknown} left to the person` : ""}` : "";
  };
  return (
    <div className="stack-lg">
      <section className="stack">
        <h1>The form that fights back</h1>
        <p className="lede">A script that fills and hopes hands over an empty form. Proofline waits for the page to settle, reads every value back and leaves consent to the person.</p>
      </section>
      <section className="panel"><Replay scenarios={scenarios} /></section>
      <section className="stack">
        <h2>All {Object.keys(FORMS).length} practice forms, in two browsers</h2>
        <dl className="figures">
          <div className="figure"><dt className="name">Known answers entered correctly</dt><dd className="value">{summary.answerable_correct.count}<small>/{summary.answerable_correct.of}</small></dd></div>
          <div className="figure"><dt className="name">Unknown answers left to the person</dt><dd className="value">{summary.unknown_left_for_person.count}<small>/{summary.unknown_left_for_person.of}</small></dd></div>
          <div className="figure"><dt className="name">Consent boxes ticked</dt><dd className="value">{summary.declarations_ticked}</dd></div>
          <div className="figure"><dt className="name">Previews pressed twice</dt><dd className="value">{summary.duplicate_previews}</dd></div>
        </dl>
        <Scroll label="Results for every form">
          <table>
            <thead><tr><th scope="col">Form</th>{browsers.map(([b, version]) => <th scope="col" key={b}>{b === "chromium" ? "Chromium" : "Firefox"} {version.split(".")[0]}</th>)}</tr></thead>
            <tbody>{Object.entries(FORMS).map(([form, { name }]) => <tr key={form}><td>{name}</td>{browsers.map(([b]) => <td key={b}>{cell(form, b)}</td>)}</tr>)}</tbody>
          </table>
        </Scroll>
        <p className="note">The forms and the assistant share an author, so this shows that it handles the traps it was built for. It isn’t a promise about forms in the wild. The <a href={`${REPOSITORY}/tree/main/docs/traces`}>Playwright traces</a> of the first form are in the repository.</p>
      </section>
    </div>
  );
}
