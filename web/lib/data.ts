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

export const SPLITS = [
  { key: "probe2", name: "Fresh pairs, second set", note: "Written and labelled after v0.2 was frozen, before any system saw them." },
  { key: "vitaminc", name: "Claims by other people", note: "A random sample of VitaminC, drawn after v0.2 was frozen. Its claims about Wikipedia passages were written and labelled by people who have nothing to do with this project." },
  { key: "probe", name: "Fresh pairs, first set", note: "Fresh for v0.1. Its failures shaped v0.2, so for v0.2 it is development data." },
  { key: "test", name: "Locked test", note: "Opened once with v0.1. The v0.2 result is a second look at the same cases." },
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
  for (const version of ["v0.2", "v0.1"]) {
    if (!exists("runs", version)) continue;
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

/** The current system's row for a case, whichever split it came from. */
export function currentRow(id: string): { row: Row; run: Run } | undefined {
  const split = allCases().get(id)?.split ?? "";
  const found = run("v0.2", split, "C") ?? run("v0.1", split, "C");
  const row = found?.rows[id];
  return found && row ? { row, run: found } : undefined;
}
