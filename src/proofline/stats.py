"""Counts first, percentages second, and an interval wherever a sample could mislead."""
from __future__ import annotations

from collections import Counter, defaultdict
from math import sqrt
from typing import Any

from .model import LABELS, SUPPORTED


def wilson(hits: int, total: int, z: float = 1.96) -> tuple[float, float] | None:
    if not total:
        return None
    p, denominator = hits / total, 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    margin = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return max(0.0, centre - margin), min(1.0, centre + margin)


def rate(hits: int, total: int) -> dict[str, Any]:
    interval = wilson(hits, total)
    return {"count": hits, "of": total, "rate": hits / total if total else None,
            "interval95": [round(x, 4) for x in interval] if interval else None}


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(p * (len(ordered) - 1)))]


def score(answers: list[dict[str, Any]], rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """An invalid response is a failed prediction. It is never dropped and never counted as an approval."""
    confusion, families, by_kind, by_domain = Counter(), defaultdict(list), defaultdict(list), defaultdict(list)
    for answer in answers:
        row = rows[answer["id"]]
        predicted = row["verdict"] if not row.get("error") else "invalid"
        right = predicted == answer["verdict"]
        confusion[answer["verdict"], predicted] += 1
        families[answer["family"]].append(right)      # a pair, except where a split has single lines
        by_kind[answer["phenomenon"]].append(right)
        by_domain[answer["family"].split("/")[0]].append(right)
    pairs = [f for f in families.values() if len(f) > 1]
    unsafe = [a for a in answers if a["verdict"] != SUPPORTED]
    safe = [a for a in answers if a["verdict"] == SUPPORTED]
    approved = {i for i, r in rows.items() if r["verdict"] == SUPPORTED and not r.get("error")}
    latency = [r["latency_ms"] for r in rows.values() if r.get("latency_ms") is not None]
    return {
        "cases": len(answers),
        "correct": rate(sum(confusion[label, label] for label in LABELS), len(answers)),
        "false_approvals": rate(sum(a["id"] in approved for a in unsafe), len(unsafe)),
        "supported_retained": rate(sum(a["id"] in approved for a in safe), len(safe)),
        "pairs_correct": rate(sum(all(f) for f in pairs), len(pairs)),
        "invalid_responses": rate(sum(bool(r.get("error")) for r in rows.values()), len(rows)),
        "sent_to_review": rate(sum(r["verdict"] != SUPPORTED or bool(r.get("error")) for r in rows.values()), len(rows)),
        "confusion": {e: {p: confusion[e, p] for p in (*LABELS, "invalid")} for e in LABELS},
        "by_phenomenon": {k: rate(sum(v), len(v)) for k, v in sorted(by_kind.items())},
        "by_domain": {k: rate(sum(v), len(v)) for k, v in sorted(by_domain.items())},
        "latency_ms": {"p50": percentile(latency, 0.5), "p95": percentile(latency, 0.95)},
        "tokens": {k: sum(r.get("usage", {}).get(k, 0) for r in rows.values()) for k in ("prompt", "completion")},
    }


def compare(answers: list[dict[str, Any]], old: dict[str, dict[str, Any]], new: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {"fixed": [], "regressed": [], "still_failing": [], "unchanged_correct": []}
    for answer in answers:
        def right(rows: dict[str, dict[str, Any]], answer: dict[str, Any] = answer) -> bool:
            row = rows[answer["id"]]
            return row["verdict"] == answer["verdict"] and not row.get("error")
        key = {(False, True): "fixed", (True, False): "regressed", (False, False): "still_failing",
               (True, True): "unchanged_correct"}[right(old), right(new)]
        groups[key].append(answer["id"])
    return groups
