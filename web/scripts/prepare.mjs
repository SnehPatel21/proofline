// Puts what the browser needs into public/: the Pyodide runtime, Proofline's own Python files and slim run data.
// Everything it writes is generated, so none of it is committed.
import fs from "node:fs";
import path from "node:path";

const web = path.resolve(import.meta.dirname, "..");
const root = path.resolve(web, "..");
const engine = path.join(web, "public", "engine");
const data = path.join(web, "public", "data");
for (const folder of [engine, data]) {
  fs.rmSync(folder, { recursive: true, force: true });
  fs.mkdirSync(folder, { recursive: true });
}

const runtime = path.join(web, "node_modules", "pyodide");
for (const file of ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]) fs.copyFileSync(path.join(runtime, file), path.join(engine, file));
fs.copyFileSync(path.join(web, "worker", "worker.mjs"), path.join(engine, "worker.mjs"));

// The part of the package that needs nothing beyond Python's standard library. Its imports are followed, so no module can be forgotten.
const source = path.join(root, "src", "proofline");
const files = { "data/keel_catalog.json": fs.readFileSync(path.join(source, "data/keel_catalog.json"), "utf-8") };
function take(module) {
  const name = `${module}.py`;
  if (files[name]) return;
  files[name] = fs.readFileSync(path.join(source, name), "utf-8");
  const here = module.endsWith("__init__") || !module.includes("/") ? "" : path.posix.dirname(module);
  for (const [, dots, from, names] of files[name].replace(/^if TYPE_CHECKING:\n(?: .*\n)+/gm, "").matchAll(/^\s*from (\.+)([\w.]*) import (.*)$/gm)) {
    const base = path.posix.join(here, "../".repeat(dots.length - 1), from.replaceAll(".", "/"));
    const wanted = fs.existsSync(path.join(source, `${base}.py`)) ? [base] : names.split(",").map((n) => path.posix.join(base, n.trim().split(" ")[0])).filter((m) => fs.existsSync(path.join(source, `${m}.py`)));
    wanted.forEach(take);
  }
}
["__init__", "domains/__init__", "engine", "additions"].forEach(take);
fs.writeFileSync(path.join(engine, "proofline.json"), JSON.stringify(files));

const lines = (file) => fs.readFileSync(file, "utf-8").split("\n").filter(Boolean).map((l) => JSON.parse(l));
const short = (text, limit = 260) => (text && text.length > limit ? `${text.slice(0, limit).replace(/\s+\S*$/, "")} …` : text ?? "");
const RANK = { contradicted: 0, insufficient: 1, supported: 2 };
const index = [];
const versions = fs.readdirSync(path.join(root, "runs")).filter((name) => /^v\d/.test(name)).sort().reverse();       // newest first
for (const split of ["probe4", "vitaminc3", "probe3", "vitaminc2", "probe2", "vitaminc", "probe", "aimed", "test", "long", "brief", "stress", "validation", "development"]) {
  const caseFile = path.join(root, "benchmark", `cases.${split}.jsonl`);
  if (!fs.existsSync(caseFile)) continue;
  const answers = new Map(lines(path.join(root, "benchmark", `answers.${split}.jsonl`)).map((a) => [a.id, a]));
  const cases = lines(caseFile).map((c) => ({ id: c.id, text: typeof c.proposal === "string" ? c.proposal : `${c.proposal.tool}(${Object.values(c.proposal.args).join(", ")})`, kind: answers.get(c.id).phenomenon, label: answers.get(c.id).verdict }));
  const runs = [];
  for (const version of versions) {
    const folder = path.join(root, "runs", version);
    for (const file of fs.readdirSync(folder).filter((f) => f.startsWith(`${split}-`)).sort()) {
      const run = JSON.parse(fs.readFileSync(path.join(folder, file), "utf-8"));
      if (run.split !== split) continue;                       // "vitaminc-dev-C-t1.json" starts like a file of the set "vitaminc"
      const rows = Object.fromEntries(Object.entries(run.rows).map(([id, row]) => {
        const reason = [...row.claims].sort((a, b) => RANK[a.verdict] - RANK[b.verdict]).find((c) => c.explanation);
        return [id, [row.error ? "invalid" : row.verdict, short(row.error || row.explanation || reason?.explanation), Math.round(row.latency_ms ?? 0)]];
      }));
      runs.push({ key: `${version}/${run.approach}/${run.trial}`, version, approach: run.approach, label: run.label, trial: run.trial, models: run.models ?? (run.model ? [run.model] : []), prompts: run.prompts, commit: run.commit.slice(0, 7), created_at: run.created_at, rows });
    }
  }
  if (!runs.length) continue;
  fs.writeFileSync(path.join(data, `${split}.json`), JSON.stringify({ cases, runs }));
  index.push(split);
}
fs.writeFileSync(path.join(data, "index.json"), JSON.stringify(index));

// Prompt versions, so two of them can be read next to each other. The current ones win over the archived ones.
const prompts = {};
for (const folder of [...versions.map((version) => path.join(root, "runs", version, "prompts")).reverse(), path.join(root, "src", "proofline", "prompts")]) {
  if (fs.existsSync(folder)) for (const file of fs.readdirSync(folder)) prompts[file.replace(".txt", "")] = fs.readFileSync(path.join(folder, file), "utf-8").trim();
}
fs.writeFileSync(path.join(data, "prompts.json"), JSON.stringify(prompts));
console.log(`Prepared the engine (${Object.keys(files).length - 1} Python modules) and ${index.length} comparison sets.`);
