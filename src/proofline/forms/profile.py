"""What is known about the applicant. Every fact carries the sentence it came from."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..model import Quote


@dataclass(frozen=True)
class Job:
    kind: str          # full-time, part-time, internship, freelance, volunteer
    employer: str
    title: str
    start: str         # YYYY-MM
    end: str
    quote: Quote

    @property
    def span(self) -> set[int]:
        first, last = (int(d[:4]) * 12 + int(d[5:7]) - 1 for d in (self.start, self.end))
        return set(range(first, last + 1))


@dataclass(frozen=True)
class Skill:
    name: str
    setting: str
    months: int | None
    quote: Quote


@dataclass
class Profile:
    name: str
    sources: dict[str, str]
    jobs: list[Job]
    skills: list[Skill]
    identity: Quote
    yes_no: dict[str, bool] = field(default_factory=dict)
    known: dict[str, tuple[str, Quote]] = field(default_factory=dict)      # name parts and contact details, each with the words on record

    @classmethod
    def load(cls, path: Path) -> Profile:
        return cls.from_dict(json.loads(path.read_text("utf-8")))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Profile:
        sources = data["sources"]

        def quote(row: dict[str, Any]) -> Quote:
            found = Quote.find(sources, row["quote"], [row["source"]])
            if found is None:
                raise ValueError(f"Not in {row['source']}: {row['quote']!r}")
            return found

        jobs = [Job(r["kind"], r["employer"], r["title"], r["start"], r["end"], quote(r)) for r in data.get("employment", [])]
        skills = [Skill(r["name"], r["setting"], r.get("months"), quote(r)) for r in data.get("skills", [])]
        # Nobody can tell from "Maria del Carmen Lopez" where the family name starts, so the parts are only known when the profile names them.
        parts = {k: {"source": data["identity"]["source"], "quote": v} for k, v in data["identity"].items() if k in ("given_name", "family_name")}
        contact = {k: {"source": data["contact"]["source"], "quote": v} for k, v in data.get("contact", {}).items() if k != "source"}
        known = {k: (row["quote"], quote(row)) for k, row in {**parts, **contact}.items()}
        return cls(data["name"], sources, sorted(jobs, key=lambda j: j.end, reverse=True), skills, quote(data["identity"]),
                   data.get("yes_no", {}), known)

    def months(self, kinds: set[str] | None = None) -> int:
        """Distinct calendar months. Two jobs in the same month count once."""
        return len(set().union(*(j.span for j in self.jobs if kinds is None or j.kind in kinds), set()))
