import { STAGES } from "@/lib/fault";
import type { Quote, Stage } from "@/lib/types";

const OUTCOME: Record<Stage["outcome"], string> = { passed: "Nothing against it", doubted: "A doubt", refused: "Refused", silent: "Nothing to say" };

/** Taking a line apart judges nothing, so that stage says how many claims it found. */
function outcome(s: Stage): string {
  return s.stage === "claims" && s.outcome === "passed" ? `${s.found.length} ${s.found.length === 1 ? "claim" : "claims"}` : OUTCOME[s.outcome];
}

function time(ms: number): string {
  return ms < 1 ? "under 1 ms" : ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
}

/** What each stage did with one case, in the order it happened. Every stage opens to show what it found, on which words, and how long it took. */
export function Trace({ steps, fault }: { steps?: Stage[]; fault?: string }) {
  if (!steps?.length) return <p className="note">This run is older than the record of the stages.</p>;
  const longest = Math.max(...steps.map((s) => s.ms), 1);
  return (
    <ol className="trace">
      {steps.map((s, i) => {
        const { name, what } = STAGES[s.stage] ?? { name: s.stage, what: "" }, asked = s.full + s.brief;
        return (
          <li key={i} className={s.outcome}>
            <details open={fault === s.stage}>
              <summary>
                <span className="stage">{name}</span>
                <span className="outcome">{outcome(s)}{fault === s.stage ? ". This is where it went wrong" : ""}</span>
                <span className="took">{time(s.ms)}<i style={{ width: `${(100 * s.ms) / longest}%` }} /></span>
              </summary>
              <div className="inside">
                <p className="note">{what}</p>
                {s.found.length ? <ul>{s.found.map((line, n) => <li key={n}>{line}</li>)}</ul> : null}
                {s.quotes.map((q: Quote, n) => <p key={n}><span className="mono note">{q.source}</span> <span className="doc">“{q.text}”</span></p>)}
                {asked ? <p className="note">{[s.full ? `${s.full} full ${s.full === 1 ? "answer" : "answers"}` : "", s.brief ? `${s.brief} short ${s.brief === 1 ? "answer" : "answers"}` : ""].filter(Boolean).join(" and ")} from the language model.</p> : null}
              </div>
            </details>
          </li>
        );
      })}
    </ol>
  );
}
