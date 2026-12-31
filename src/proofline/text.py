"""Words, sentences and offsets. No language model and no third-party packages."""
from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass

WORD = re.compile(r"[A-Za-z]+(?:[.'’][A-Za-z]+)*[+#]*|\d+(?:[.,]\d+)*", re.UNICODE)
# A full stop and a capital, a blank line, a bullet, or a line that ends a thought. Pasted notes often have no full stops at all.
_LABEL = r"[A-Za-z][\w ,()/&'-]{0,40}:\s"
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(£$€₹])|\s*\n\s*\n\s*|\s*\n\s*(?=(?:[-•*–·▪◦]|\d{1,2}[.)])\s)|(?<=[.:;!?])\s*\n\s*|\n\s*(?=[A-Z0-9\"“£$€₹])|\n\s*(?=" + _LABEL + ")")
LABELLED = re.compile(_LABEL)     # "city: Leeds"
ABBREVIATION = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Mx|Prof|St|Sr|Jr|No|approx|vs|Inc|Ltd|Co|Dept|Fig|Eng|Univ|Sgt|Rev|Hon|e\.g|i\.e|[A-Z])\.$")
CARRIES_ON = re.compile(r"(?:,|\b(?:the|an?|of|and|or|to|in|for|with|by|at|on|from|my|our|their|his|her|as|that|which))$", re.I)

STOP = frozenset("""
a an the and or but of to in on at by for from with without into onto over under up down as is are was were be
been being it its this that these those there their them they he she his her my our your i we you who whom
which what when where how than then so such both each every all any some no not nor do does did done has have
had having will would can could should may might must also more most about after before during between through
across per via within while if because plus out off only own same other another s t least
""".split())  # noqa: SIM905

# Equivalences that hold in any domain. Kept short on purpose: anything subtler belongs to the semantic judge.
SYNONYMS = [
    "build create develop make construct implement write author assemble",
    "help assist contribute support participate",
    "close resolve settle finish complete",
    "reduce cut lower decrease drop fall shrink",
    "raise increase improve grow rise gain",
    "reply answer respond handle",
    "move migrate transfer",
    "accurate accuracy",
    "set define",
    "run execute perform evaluation execution",
    "submit open propose",
    "ship release launch deliver",
    "teach workshop",
    "email correspondence message",
    "tenure employment experience work job role",
]
IRREGULAR = {
    "built": "build", "made": "make", "wrote": "write", "written": "write", "ran": "run", "led": "lead", "fell": "fall",
    "rose": "rise", "grew": "grow", "taught": "teach", "won": "win", "held": "hold", "took": "take", "sent": "send",
    "people": "person", "staff": "person", "went": "go", "began": "begin", "brought": "bring", "analyses": "analysis",
    "queries": "query", "libraries": "library", "companies": "company", "studying": "study",
    "using": "use", "used": "use", "uses": "use",
}


@dataclass(frozen=True)
class Token:
    text: str
    start: int
    end: int

    @property
    def low(self) -> str:
        return self.text.lower().replace("’", "'")


def tokens(text: str) -> list[Token]:
    return [Token(m.group(), m.start(), m.end()) for m in WORD.finditer(text)]


def stem(word: str) -> str:
    word = word.lower().replace("’", "'").removesuffix("'s").rstrip("'")
    word = IRREGULAR.get(word, word)
    if len(word) > 4 and word.endswith(("ies", "ied")):
        return word[:-3] + "y"
    for suffix in ("ing", "ed"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            base = word[: -len(suffix)]
            if len(base) > 3 and base[-1] == base[-2] and base[-1] not in "ls":
                base = base[:-1]
            return base.rstrip("e")
    if len(word) > 4 and word.endswith(("ches", "shes", "sses", "xes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    return word.rstrip("e") if len(word) > 3 else word


GROUP: dict[str, str] = {}
for _row in SYNONYMS:
    _words = _row.split()
    for _word in _words:
        GROUP[stem(_word)] = stem(_words[0])


def concept(word: str) -> str:
    root = stem(word)
    return GROUP.get(root, root)


def content(text: str) -> set[str]:
    """Meaning-bearing stems, with stop words and bare numbers removed."""
    return {concept(t.text) for t in tokens(text) if t.low not in STOP and not t.text[0].isdigit()}


def sentences(text: str) -> list[tuple[int, int]]:
    spans, start = [], 0
    for match in SENTENCE_END.finditer(text):
        before, gap = text[start:match.start()], match.group()
        if "\n" not in gap:
            if ABBREVIATION.search(before):
                continue
        elif gap.count("\n") == 1 and not re.search(r"[.:;!?]$", before) and not re.match(r"(?:[-•*–·▪◦]|\d{1,2}[.)])\s", text[match.end():]):
            line, after = before.rsplit("\n", 1)[-1].lstrip(), text[match.end():]
            sheet = LABELLED.match(line) and LABELLED.match(after)      # one labelled line after another is data, and each holds its own statement
            if not sheet and (after[0].islower() or len(line) >= 60 or CARRIES_ON.search(line)):   # a long line was wrapped, not ended
                continue
        if before.strip():
            spans.append((start, match.start()))
        start = match.end()
    if text[start:].strip():
        spans.append((start, len(text)))
    return spans


def sentence_at(spans: list[tuple[int, int]], at: int) -> tuple[int, int] | None:
    """The sentence that holds a position, or None between two sentences."""
    i = bisect_right(spans, at, key=lambda s: s[0]) - 1
    return spans[i] if i >= 0 and at < spans[i][1] else None


def clause_around(text: str, start: int, end: int) -> tuple[int, int]:
    """The comma-, conjunction- or sentence-bounded stretch holding a span, for display and local context."""
    left = max((m.end() for m in re.finditer(r"[,;]\s+|[.!?]\s+(?=[A-Z0-9])|\s(?:and|plus|but|while|after|before)\s", text[:start])), default=0)
    right = re.search(r"[,;]\s|\s(?:and|plus|but|while|after|before)\s|[.!?](?:\s|$)", text[end:])
    return left, end + right.start() if right else len(text)
