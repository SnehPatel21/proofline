import "server-only";
import fs from "node:fs";
import path from "node:path";
import type { Case, Row, Run } from "./types";

/** Everything on this site is read from the repository's own run files at build time. */
const ROOT = path.resolve(process.cwd(), "..");
const at = (...parts: string[]) => path.join(ROOT, ...parts);

export function readJson<T>(...parts: string[]): T {
  return JSON.parse(fs.readFileSync(at(...parts), "utf-8")) as T;
}

export function exists(...parts: string[]): boolean {
  return fs.existsSync(at(...parts));
}

function readLines<T>(...parts: string[]): T[] {
  return fs.readFileSync(at(...parts), "utf-8").split("\n").filter(Boolean).map((line) => JSON.parse(line) as T);
}

/** Newest first. A version is a folder of results in runs/. */
export const VERSIONS = fs.readdirSync(at("runs")).filter((name) => /^v\d/.test(name)).sort().reverse();
export const CURRENT = VERSIONS[0]!;

export const SPLITS = [
  { key: "probe4", name: "Fresh pairs, fourth set", note: "Written and labelled after v0.4 was frozen, before any system saw them." },
  { key: "vitaminc3", name: "Claims by other people, third sample", note: "A random sample of VitaminC, drawn after v0.4 was frozen. Its claims about Wikipedia passages were written and labelled by people who have nothing to do with this project." },
  { key: "ragtruth", name: "Answers of language models, marked by other people", note: "Sentences that language models wrote about a text. The makers of RAGTruth paid people to mark what the text does not back. Drawn after v0.4 was frozen. The texts belong to others, so only the results are here." },
  { key: "probe3", name: "Fresh pairs, third set", note: "Fresh for v0.3. Its failures shaped v0.4, so for v0.4 it is development data." },
  { key: "vitaminc2", name: "Claims by other people, second sample", note: "Drawn from VitaminC after v0.3 was frozen. v0.4 was tried on it before it was finished, so for v0.4 it is no longer fresh." },
  { key: "probe2", name: "Fresh pairs, second set", note: "Fresh for v0.2. Its failures shaped v0.3, so for v0.3 it is development data." },
  { key: "vitaminc", name: "Claims by other people, first sample", note: "Drawn from VitaminC after v0.2 was frozen. Two of its mistakes led to a change in v0.3, so for v0.3 it is no longer fresh." },
  { key: "probe", name: "Fresh pairs, first set", note: "Fresh for v0.1. Its failures shaped v0.2." },
  { key: "aimed", name: "Aimed at what v0.3 changed", note: "Only joined facts, long lines, who did it, limits, and products with their kind. Fresh for v0.3, development data for v0.4. It cannot say how often such lines come up." },
  { key: "test", name: "Locked test", note: "Opened once for each version, so only the first look was fresh." },
  { key: "long", name: "Long lines", note: "Several claims in one line, one of them wrong. v0.3 was built with it." },
  { key: "brief", name: "Joined facts", note: "The examples from the task and more like them. Does a product establish its kind, and do two facts belong together? v0.3 was built with it." },
  { key: "stress", name: "Hard single lines", note: "True lines from other trades, reworded lies and wrong numbers. Written to find mistakes in v0.2 while it was being built." },
  { key: "validation", name: "Validation", note: "Used to choose between versions." },
  { key: "development", name: "Development", note: "Used to write the checks." },
] as const;
export type Split = (typeof SPLITS)[number]["key"];

let cases: Map<string, Case> | undefined;
export function allCases(): Map<string, Case> {
  if (cases) return cases;
  cases = new Map();
  for (const { key } of SPLITS) {
    if (!exists("benchmark", `cases.${key}.jsonl`)) continue;
    const answers = new Map(readLines<{ id: string }>("benchmark", `answers.${key}.jsonl`).map((a) => [a.id, a]));
    const families = new Map<string, string>();
    for (const row of readLines<Omit<Case, "split">>("benchmark", `cases.${key}.jsonl`)) {
      const full = { ...row, ...answers.get(row.id), split: key } as Case;
      const other = families.get(full.family);
      if (other) { full.pair = other; cases.get(other)!.pair = full.id; }
      families.set(full.family, full.id);
      cases.set(full.id, full);
    }
  }
  return cases;
}

let runs: Run[] | undefined;
export function allRuns(): Run[] {
  if (runs) return runs;
  runs = [];
  for (const version of VERSIONS) {
    for (const file of fs.readdirSync(at("runs", version)).filter((f) => f.endsWith(".json")).sort()) {
      const data = readJson<Run & { model?: string | null }>("runs", version, file);
      if (!data.rows || !data.score) continue;
      runs.push({ ...data, version, models: data.models ?? (data.model ? [data.model] : []) });
    }
  }
  return runs;
}

export function run(version: string, split: string, approach: string, trial = 1): Run | undefined {
  return allRuns().find((r) => r.version === version && r.split === split && r.approach === approach && r.trial === trial);
}

/** The newest run of an approach. The runs are in that order already. */
export function newest(split: string, approach: string): Run | undefined {
  return allRuns().find((r) => r.split === split && r.approach === approach && r.trial === 1);
}

/** The current system's row for a case, whichever split it came from. */
export function currentRow(id: string): { row: Row; run: Run } | undefined {
  const found = newest(allCases().get(id)?.split ?? "", "C");
  const row = found?.rows[id];
  return found && row ? { row, run: found } : undefined;
}
