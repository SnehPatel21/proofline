"""Record what Keel's own C# validator says about a spread of calls.

    git clone https://github.com/SnehPatel21/keel .keel && git -C .keel checkout <KEEL_REVISION>
    python tools/keel-fixture/record.py            rewrite tests/data/keel_validator.jsonl and the catalog
    python tools/keel-fixture/record.py --check    fail if either file is out of date
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from proofline.domains.keel_tools import KEEL_REVISION, catalog  # noqa: E402

UUID = "019fe637-0000-7000-8000-000000000001"
GOOD = {"date-time": "2026-03-10T06:00:00+05:30", "date": "2026-03-10", "uuid": UUID}
BAD_STRINGS = ["", "soon", "2026-03-10", "2026-03-10T06:00:00", "2026-03-10T06:00:00Z", "2026-13-40T06:00:00Z", "x" * 513]
ODD = [None, 5, 5.5, True, [], {}, -1, 0, 5000, 5001]


def value(name: str, spec: dict) -> object:
    if name in ("to", "to_date", "period_a_to", "period_b_to"):
        return "2026-03-11T06:00:00+05:30" if spec.get("format") == "date-time" else "2026-03-11"
    if "enum" in spec:
        return spec["enum"][0]
    if spec["type"] == "integer":
        return spec.get("minimum", 1)
    return GOOD.get(spec.get("format", ""), "BLR-01")


def calls() -> list[dict]:
    out = [{"tool": "drop_tables", "args": {}}, {"tool": "GET_ENTRY", "args": {}}, {"tool": "get_entry", "args": []}]
    for tool, entry in catalog().items():
        specs, required = entry["parameters"]["properties"], entry["parameters"]["required"]
        full = {name: value(name, spec) for name, spec in specs.items()}
        out += [{"tool": tool, "args": full}, {"tool": tool, "args": {k: full[k] for k in required}}, {"tool": tool, "args": {}}]
        out += [{"tool": tool, "args": {**full, extra: "x"}} for extra in ("tenant_id", "SQL", "colour")]
        for name in specs:
            out += [{"tool": tool, "args": {k: v for k, v in full.items() if k != name}}]
            out += [{"tool": tool, "args": {**full, name: bad}} for bad in [*BAD_STRINGS, *ODD, "alert"]]
        if {"from", "to"} <= set(specs):
            out += [{"tool": tool, "args": {**full, "from": full["to"], "to": full["from"]}},
                    {"tool": tool, "args": {**full, "to": full["from"]}}]
    return out


def keel(*args: str, stdin: str = "") -> str:
    head = subprocess.run(["git", "-C", str(ROOT / ".keel"), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head != KEEL_REVISION:
        raise SystemExit(f".keel is at {head or 'nothing'}, expected {KEEL_REVISION}")
    done = subprocess.run(["dotnet", "run", "--project", str(ROOT / "tools/keel-fixture"), "--", *args],
                          input=stdin, capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise SystemExit(done.stdout + done.stderr)
    return done.stdout


def main() -> int:
    batch = calls()
    verdicts = [json.loads(line) for line in keel("validate", stdin="".join(json.dumps(c) + "\n" for c in batch)).splitlines()]
    if len(verdicts) != len(batch):
        raise SystemExit("Keel answered a different number of calls than it was asked")
    recorded = "".join(json.dumps({**call, **verdict}) + "\n" for call, verdict in zip(batch, verdicts, strict=True))
    exported = keel("catalog").replace("\r\n", "\n")
    targets = {ROOT / "tests/data/keel_validator.jsonl": recorded, ROOT / "src/proofline/data/keel_catalog.json": exported}
    if "--check" in sys.argv:
        stale = [p.name for p, body in targets.items() if not p.exists() or p.read_text("utf-8") != body]
        print(f"stale: {stale}" if stale else f"{len(batch)} verdicts and the catalog match Keel at {KEEL_REVISION[:7]}")
        return 1 if stale else 0
    for path, body in targets.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, "utf-8", newline="\n")
    print(f"recorded {len(batch)} verdicts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
