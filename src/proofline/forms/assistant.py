"""Drives a page with Playwright.

The loop is observe, fill, observe again. Nothing sleeps. A value counts as filled only after it has been read
back, and the preview is pressed in the same browser task that confirms every value is still there.
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from importlib.resources import files
from typing import TYPE_CHECKING, Any

from .profile import Profile
from .questions import ASK, FILL, LEAVE, PROTECTED, Answer, Field, dialling, understand

if TYPE_CHECKING:
    from playwright.sync_api import Page

MAX_ROUNDS = 25
SCRIPT = (files("proofline.forms") / "page.js").read_text("utf-8")


@dataclass
class Outcome:
    """What happened to one field."""
    title: str
    type: str
    status: str            # filled, kept_user_value, needs_person, left_blank, protected
    value: str = ""
    why: str = ""
    question: str = ""
    quotes: list[dict[str, Any]] = field(default_factory=list)
    refills: int = 0


@dataclass
class Report:
    outcomes: dict[str, Outcome]
    preview: dict[str, Any] | None
    preview_clicks: int
    stopped: str = ""      # why no preview was made
    problems: list[str] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)

    @property
    def questions(self) -> list[str]:
        return list(dict.fromkeys(o.question for o in self.outcomes.values() if o.question))

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "questions": self.questions}


class Assistant:
    def __init__(self, page: Page, profile: Profile, timeout_ms: int = 15_000, frame: Callable[[str], None] | None = None) -> None:
        self.page, self.profile, self.timeout, self.frame = page, profile, timeout_ms, frame
        self.answers: dict[str, Answer] = {}
        self.fields: dict[str, Field] = {}
        self.first_seen: dict[str, str] = {}     # protected key -> state when first seen, and what the page itself put into a field that is left to the person
        self.entered: set[str] = set()
        self.folded: list[str] = []
        self.refills: dict[str, int] = {}
        self.steps: list[dict[str, Any]] = []
        self.started = time.perf_counter()
        self.last_answered = ""
        page.add_init_script(SCRIPT)

    # --- observing ------------------------------------------------------------------------------------------

    def log(self, kind: str, what: str, note: str = "") -> None:
        self.steps.append({"ms": round((time.perf_counter() - self.started) * 1000), "kind": kind, "what": what, "note": note})
        if self.frame:
            self.frame(kind)

    def call(self, name: str, *args: Any) -> Any:
        return self.page.evaluate("([name, args]) => window.__proofline[name](...args)", [name, list(args)])

    def settle(self) -> bool:
        from playwright.sync_api import TimeoutError as Timeout
        try:
            self.page.wait_for_function("window.__proofline && window.__proofline.settled()", timeout=self.timeout)
            return True
        except Timeout:
            return False

    def observe(self) -> dict[str, Field]:
        seen = {}
        for row in self.call("snapshot"):
            known = self.fields.get(row["key"])
            # A field that appears after an answer is a follow-up to that question.
            context = known.context if known else (self.last_answered if self.fields else "")
            seen[row["key"]] = Field(**{**row, "options": tuple(row["options"])}, context=context)
        labels = tuple("Country code" if dialling(item.options) else item.label for item in {**self.fields, **seen}.values())
        for key, item in seen.items():
            if key not in self.answers:
                self.answers[key] = answer = self.fitting(item, understand(item, self.profile, labels))
                if answer.action == PROTECTED:
                    self.first_seen[key] = item.value
                if self.fields:
                    self.log("revealed", item.title, "This field was not there before.")
            if self.answers[key].action in (ASK, LEAVE):
                self.first_seen[key] = item.value       # a page may change its own suggestion while the form is being filled in
        self.fields, self.folded = {**self.fields, **seen}, self.call("folded")
        return seen

    def fitting(self, item: Field, answer: Answer) -> Answer:
        """The answer in a writing that the page takes. If it takes none, the field stays as it is and the person is asked."""
        if answer.action != FILL or item.options:
            return answer
        fit = self.call("fits", item.key, [answer.value, *answer.ways])
        if not fit["found"] or fit["way"] == answer.value:
            return answer
        if fit["way"]:
            return replace(answer, value=fit["way"], why=f"{answer.why} Written the way the page takes it.")
        return Answer(ASK, why=f"The record says {answer.value}, and the page does not take that: {fit['says'] or 'wrong format'}", question=f"What belongs here: {item.title}", quotes=answer.quotes)

    # --- acting ---------------------------------------------------------------------------------------------

    def target(self, key: str, edits: dict[str, str]) -> str:
        """What the field should hold: the person's own value if they entered one, otherwise the evidenced one, otherwise what the page put there."""
        if key in edits:
            return edits[key]
        answer = self.answers[key]
        return answer.value if answer.action == FILL else self.first_seen.get(key, "")

    def fill(self, item: Field, value: str) -> bool:
        """Returns False when the control vanished mid-action. The next round finds it again."""
        from playwright.sync_api import Error
        self.call("announce", item.key, value)
        try:
            if item.type == "radio":
                return bool(self.call("choose", item.key, value))
            element = self.page.evaluate_handle("key => window.__proofline.element(key)", item.key).as_element()
            if element is None:
                return False
            if item.type == "select":
                element.select_option(label=value) if value else element.select_option(value="")
            else:
                element.fill(value)
            return True
        except Error as problem:
            self.log("lost", item.title, str(problem).splitlines()[0])
            return False

    def run(self, before_preview: Callable[[Page], None] | None = None) -> Report:
        self.log("open", self.page.url.rsplit("/", 1)[-1])
        for _ in range(MAX_ROUNDS):
            if not self.settle():
                return self.report(None, 0, "The page never finished loading.")
            seen, edits = self.observe(), self.call("edits")
            wrong = [(item, self.target(key, edits)) for key, item in seen.items()
                     if self.answers[key].action != PROTECTED and item.value != self.target(key, edits)
                     and (self.answers[key].action == FILL or key in edits)]
            if wrong:
                item, value = wrong[0]
                if item.key in self.entered:
                    self.refills[item.key] = self.refills.get(item.key, 0) + 1
                    self.log("reset", item.title, "The page dropped this value. Filling it again.")
                if self.fill(item, value):
                    self.entered.add(item.key)
                    self.last_answered = item.label
                    self.log("fill", item.title, value)
                continue        # one action, then look at the page again: answers can change the form
            if before_preview:
                hook, before_preview = before_preview, None
                hook(self.page)
                continue
            if not self.call("hasPreview"):
                buttons = ", ".join(self.call("buttons")) or "none"
                return self.report(None, 0, f"There is no preview, only: {buttons}. Sending is left to the person.")
            expected = {key: self.target(key, edits) for key, a in self.answers.items() if key in seen and a.action != PROTECTED}
            result = self.call("previewIfIntact", expected, {k: v for k, v in self.first_seen.items() if k in seen})
            if result["ok"]:
                self.log("preview", "Preview pressed once")
                return self.read_back(expected, result["names"], edits)
            self.log("recheck", "Preview held back", f"{result['reason']}: {', '.join(result.get('changed', []) + result.get('unknown', []))}")
        return self.report(None, 0, f"The form was still changing after {MAX_ROUNDS} rounds.")

    # --- reading back ---------------------------------------------------------------------------------------

    def read_back(self, expected: dict[str, str], names: dict[str, str], edits: dict[str, str]) -> Report:
        text = self.page.locator("output").first.text_content(timeout=self.timeout) or ""
        problems = []
        try:
            shown = json.loads(text)
        except json.JSONDecodeError:
            shown = None
            problems.append("The preview could not be read.")
        if shown is not None:
            for key, value in expected.items():
                item = self.fields[key]
                got = str(shown.get(names.get(key, ""), ""))
                if got != value:
                    problems.append(f"{item.title}: entered {value!r}, preview shows {got!r}")
            if shown.get("previews") != 1:
                problems.append(f"Expected one preview, counted {shown.get('previews')}")
        self.log("read", "Preview read back", "; ".join(problems) or "Every value matches.")
        return self.report(shown, 1, problems=problems, edits=edits)

    def report(self, preview: dict[str, Any] | None, clicks: int, stopped: str = "", problems: list[str] | None = None,
               edits: dict[str, str] | None = None) -> Report:
        edits = self.call("edits") if edits is None else edits
        if stopped:
            self.log("stop", "Stopped before previewing", stopped)
        outcomes = {}
        problems = list(problems or [])
        held = {row["key"]: row["value"] for row in self.call("snapshot")} if stopped else {}       # before a preview every value was just confirmed
        for key, answer in self.answers.items():
            item = self.fields[key]
            status = {FILL: "filled", ASK: "needs_person", LEAVE: "left_blank", PROTECTED: "protected"}[answer.action]
            value, why, question = answer.value, answer.why, answer.question
            if answer.action == PROTECTED:
                value = edits.get(key, self.first_seen.get(key, ""))
                if value and key not in edits:
                    problems.append(f"{item.title}: the page {'ticked' if item.type == 'checkbox' else 'filled in'} this in advance. Please check it.")
            elif key in edits:
                status, value = "kept_user_value", edits[key]
                question = ""
                if answer.action == FILL and edits[key] != answer.value:
                    why = f"You entered {edits[key]!r}. The record supports {answer.value!r}. {answer.why}"
                    problems.append(f"{item.title}: your value {edits[key]!r} differs from the record, which supports {answer.value!r}.")
            elif answer.action in (ASK, LEAVE) and self.first_seen.get(key):
                problems.append(f"{item.title}: the page has already put {self.first_seen[key]!r} there. Please check it.")
            elif answer.action == FILL and stopped and held.get(key) != answer.value:
                # What was entered is one thing, and what the page holds now is another. Only the second is reported.
                value = held.get(key, "")
                if key not in held:
                    status, why = "left_blank", "The page has taken this question back."
                else:
                    status, why = "filled" if value and key in self.entered else "needs_person", f"The record says {answer.value}, and the page did not keep it."
                    question = "" if status == "filled" else f"What belongs here: {item.title}"
                    if value:
                        problems.append(f"{item.title}: the page holds {value!r} where the record says {answer.value!r}. Please check it.")
            elif answer.action == FILL and item.invalid:
                problems.append(f"{item.title}: the page does not accept {answer.value!r}: {item.invalid}")
            outcomes[key] = Outcome(item.title, item.type, status, value, why, question,
                                    [asdict(q) for q in answer.quotes], self.refills.get(key, 0))
        problems += [f"{f'“{part}”' if part else 'One part of the page'} is folded shut, and what it asks was not read. Please open it." for part in self.folded]
        return Report(outcomes, preview, clicks, stopped, problems, self.steps)


def complete(page: Page, url: str, profile: Profile, before_preview: Callable[[Page], None] | None = None,
             frame: Callable[[str], None] | None = None) -> Report:
    assistant = Assistant(page, profile, frame=frame)
    page.goto(url)
    return assistant.run(before_preview)


def naive_fill(page: Page, url: str, log: Callable[[int, str, str, str], None] | None = None) -> dict[str, Any]:
    """The mistake this module exists to avoid: fill by ID straight away, wait for "Ready", never look back."""
    started = time.perf_counter()

    def note(kind: str, what: str, detail: str = "") -> None:
        if log:
            log(round((time.perf_counter() - started) * 1000), kind, what, detail)

    page.goto(url)
    note("open", url.rsplit("/", 1)[-1])
    page.fill("#name", "Asha Demo")
    page.fill("#months", "14")
    if page.locator("#years").count():
        page.fill("#years", "1")
    note("fill", "All fields filled at once", "The page is still loading.")
    page.locator("#state", has_text="Ready").wait_for(timeout=15_000)
    note("reset", "The page rebuilt the form", "Every value is gone. The script does not look.")
    page.click("button")
    note("preview", "Preview pressed", "Empty values go into the preview.")
    return json.loads(page.locator("output").text_content() or "{}")
