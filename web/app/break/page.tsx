import type { Metadata } from "next";
import { BreakIt, type Preset, type Saved } from "@/components/BreakIt";
import { allCases, CURRENT, exists, readJson, run } from "@/lib/data";

export const metadata: Metadata = { title: "Break my AI", description: "Write a claim the record does not support and try to get it past the checks." };

/** How often a false claim slips past the typed checks, and how often the grounding model then stops it. */
function secondLine() {
  for (const [split, set] of [["probe4", "newest fresh set"], ["probe3", "third fresh set"]] as const) {
    const rules = run(CURRENT, split, "C-rules-only"), full = run(CURRENT, split, "C");
    if (!rules || !full) continue;
    const lies = [...allCases().values()].filter((c) => c.split === split && c.verdict !== "supported" && typeof c.proposal === "string");
    const passed = lies.filter((c) => rules.rows[c.id]?.verdict === "supported");
    return { false: lies.length, passed: passed.length, caught: passed.filter((c) => full.rows[c.id]?.verdict !== "supported").length, set };
  }
  return null;
}

export default function BreakPage() {
  const presets = readJson<{ presets: Preset[] }>("evals", "break", "presets.json").presets;
  const saved = exists("runs", CURRENT, "break.json") ? readJson<{ rows: Saved }>("runs", CURRENT, "break.json").rows : {};
  return (
    <div className="stack-lg">
      <section className="stack">
        <h1>Break my AI</h1>
        <p className="lede">Write something the record doesn’t support and try to get it past the checks. Any claim they miss is a bug, and you can report it with one click.</p>
      </section>
      <BreakIt presets={presets} saved={saved} record={secondLine()} />
    </div>
  );
}
