// Next.js names its prefetch files after their route, with dots: "__next.evidence.__PAGE__.txt". On Windows the export
// leaves the backslashes in, which makes folders, and every prefetch ends in a 404. This puts the names right.
import fs from "node:fs";
import path from "node:path";

const out = path.resolve(import.meta.dirname, "..", "out");
let renamed = 0;
for (const entry of fs.readdirSync(out, { recursive: true, withFileTypes: true })) {
  if (!entry.isFile() || !entry.name.endsWith(".txt")) continue;
  const parts = path.relative(out, path.join(entry.parentPath, entry.name)).split(path.sep);
  const first = parts.findIndex((p) => p.startsWith("__next."));
  if (first < 0 || first === parts.length - 1) continue;
  fs.renameSync(path.join(out, ...parts), path.join(out, ...parts.slice(0, first), parts.slice(first).join(".")));
  renamed++;
}
if (renamed) console.log(`Renamed ${renamed} prefetch files.`);
