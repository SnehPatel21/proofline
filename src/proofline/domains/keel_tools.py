"""Keel's tool catalog and argument validator.

The catalog is exported from Keel's own C# source at a pinned revision (tools/keel-fixture). The validator is
a port, held to the original by tests/test_keel_conformance.py, which replays verdicts recorded from .NET. It never
accepts what Keel refuses. It is stricter in one way: spellings such as "10 March 2026", which .NET also reads, are refused.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cache
from importlib.resources import files
from typing import Any

MOMENT = re.compile(r"\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:[Zz]|[+-]\d\d:\d\d)?)?")
DAY = re.compile(r"\d{4}-\d\d-\d\d(?:T\d\d:\d\d:\d\d)?")
IDENTIFIER = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}|[0-9a-f]{32}", re.I)
KEEL_REVISION = "98592e1d5561cae4c4d1e3d0e6770b8fc5b87687"
FORBIDDEN = {"tenant_id", "tenantid", "tenant", "user_id", "actor_id", "role", "sql", "query", "limit_bypass", "row_cap"}


@cache
def catalog() -> dict[str, dict[str, Any]]:
    rows = json.loads((files("proofline") / "data" / "keel_catalog.json").read_text("utf-8"))
    return {row["name"]: row for row in rows}


@dataclass(frozen=True)
class Validation:
    ok: bool
    code: str | None = None
    message: str = ""


def parse_time(raw: Any) -> datetime | None:
    """An ISO 8601 time, or None. Python alone would also take "20260310" and an offset of 15 hours."""
    if not isinstance(raw, str) or not MOMENT.fullmatch(raw):
        return None
    try:
        moment = datetime.fromisoformat(raw.replace("Z", "+00:00").replace("z", "+00:00"))
    except (ValueError, OverflowError):
        return None
    return moment if abs(moment.utcoffset() or timedelta(0)) <= timedelta(hours=14) else None


def bad_value(spec: dict[str, Any], value: Any, required: bool) -> str | None:
    if value is None:
        return "is required and cannot be null" if required else None
    kind, fmt = spec["type"], spec.get("format")
    if kind == "integer":
        if isinstance(value, bool) or not isinstance(value, int):     # Keel refuses 5.0 as well
            return "must be an integer"
        if "minimum" in spec and value < spec["minimum"]:
            return f"must be at least {spec['minimum']}"
        if "maximum" in spec and value > spec["maximum"]:
            return f"must be at most {spec['maximum']}"
        return None
    if kind == "number":
        return None if isinstance(value, (int, float)) and not isinstance(value, bool) else "must be a number"
    if kind == "boolean":
        return None if isinstance(value, bool) else "must be true or false"
    if not isinstance(value, str):
        return "must be a string"
    if "enum" in spec:
        return None if value in spec["enum"] else "must be one of " + ", ".join(spec["enum"])
    if fmt == "uuid":
        if not IDENTIFIER.fullmatch(value):
            return "must be a UUID"
    elif fmt == "date-time":
        if parse_time(value) is None:
            return "must be an ISO 8601 timestamp"
        if parse_time(value).tzinfo is None:
            return "must carry a UTC offset or 'Z'"
    elif fmt == "date":
        # Keel accepts a timestamp without an offset here and drops its time of day (DateOnly.TryParse).
        # Mirrored so the port stays faithful. See DECISIONS.md.
        if not DAY.fullmatch(value) or parse_time(value) is None:
            return "must be a date, YYYY-MM-DD"
    elif len(value.encode("utf-16-le", "surrogatepass")) > 2 * 512:     # .NET counts UTF-16 units
        return "is longer than 512 characters"
    return None


def validate(tool: str, args: Any) -> Validation:
    """Same order and same deny codes as Keel.Ai.ToolValidator."""
    entry = catalog().get(tool) if isinstance(tool, str) else None
    if entry is None:
        return Validation(False, "UNKNOWN_TOOL", f"There is no tool named '{tool}'.")
    if not isinstance(args, dict):
        return Validation(False, "BAD_ARGUMENTS", "Arguments must be a JSON object.")
    specs, required = entry["parameters"]["properties"], entry["parameters"]["required"]
    for name in args:
        if name.lower() in FORBIDDEN:
            return Validation(False, "FORBIDDEN_ARGUMENT", f"'{name}' comes from the session, never from the model.")
    for name in args:
        if name not in specs:
            return Validation(False, "UNKNOWN_ARGUMENT", f"'{tool}' has no argument '{name}'.")
    for name in required:
        if name not in args:
            return Validation(False, "MISSING_ARGUMENT", f"'{tool}' requires '{name}'.")
    for name, value in args.items():
        if problem := bad_value(specs[name], value, name in required):
            return Validation(False, "BAD_ARGUMENT_TYPE", f"'{name}' {problem}.")
    start, end = parse_time(args.get("from")), parse_time(args.get("to"))
    if start and end and end <= start:
        return Validation(False, "BAD_WINDOW", "'to' must be after 'from'.")
    return Validation(True)


# --- the first programming checkpoint -----------------------------------------------------------------------

ASSET = re.compile(r"(?<![A-Za-z0-9-])[A-Za-z]{2,5}-\d+[A-Za-z]?(?![A-Za-z0-9]|-\w)")
WITHDRAWN = re.compile(rf"\b(?:ignore|not|scratch|forget|instead of|rather than)\s+(?P<id>{ASSET.pattern})", re.I)
MEANT = re.compile(rf"\b(?:i meant|i mean|make that|actually|correction[:,]?)\s+(?P<id>{ASSET.pattern})", re.I)


def requested_assets(question: str) -> list[str]:
    """Complete asset IDs the user still wants, in order, after explicit corrections.

    Policy: "I meant X" replaces everything named before it. "Ignore Y" and "not Y" withdraw Y. Anything
    short of those words is not a correction, and two surviving IDs are two requests.
    """
    ids = [(m.start(), m.group().upper()) for m in ASSET.finditer(question)]
    withdrawn = {m["id"].upper() for m in WITHDRAWN.finditer(question)}
    if meant := list(MEANT.finditer(question)):
        last, later = meant[-1], {m["id"].upper() for m in WITHDRAWN.finditer(question, meant[-1].end())}
        withdrawn = {name for at, name in ids if at < last.start("id")} - {last["id"].upper()} | later     # the last word counts
    return list(dict.fromkeys(name for _, name in ids if name not in withdrawn))


def check_asset(question: str, proposed_asset: str) -> str:
    """Compare complete IDs. A substring test would let BLR-01 answer a question about BLR-010."""
    wanted = requested_assets(question)
    if len(wanted) != 1:
        return "insufficient"
    return "supported" if wanted[0] == proposed_asset.strip().upper() else "contradicted"
