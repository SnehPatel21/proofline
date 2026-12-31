"""The separate claims in one line.

"Night porter who handled late check-ins, cooked the breakfast and got an engineer out at 3 a.m." makes four claims. Read
as a whole, the three true ones carried the false one through: of 32 long lines with one wrong detail each, the reading
model approved five. Asked about each part alone it is as good as on short lines. So a line is cut into its claims, and
each becomes a sentence that can be judged by itself.

The cut is only made where a new claim plainly begins. Half a sentence ("and radios") says nothing anybody could judge, and
a verb after "a tool that" may tell what the tool does. Whatever is not cut is still read with the rest of its part. And
what the notes name in one breath stays together: from "Counter, stock room, deliveries." nobody could tell what
"Looked after the stock room" adds to "Looked after the counter".
"""
from __future__ import annotations

import re
from typing import NamedTuple

from .. import quantity as qty
from ..text import sentences
from .resume import (
    A_ROLE_DOING,
    A_SETTING,
    ACTION,
    OF_A_PERSON,
    PRESENT,
    _head,
    _names_a_job,
    _past,
    with_subject,
)


class Part(NamedTuple):
    start: int
    end: int
    text: str           # the claim as a sentence of its own


class Piece(NamedTuple):
    start: int
    end: int
    carried: str = ""       # the verb it shares with the claim before it: "the map" in "drew the floor plan and the map"
    today: bool = False     # told in the present, by somebody: "who takes calls and orders the stock"
    listed: bool = False    # several things under one verb that the record names in one breath


BREAK = re.compile(r"\s*;\s+|\s*,\s+(?:(?:and|who|plus|then|but)\s+)?|\s+(?:and|who|plus|then|but|as well as)\s+", re.I)
ADVERB = re.compile(r"(?:(?:also|then|later|now|successfully|personally|regularly|recently|even|still|currently)\s+)+", re.I)
STILL_DOES = re.compile(r"\b(?:also|now|still|currently|regularly)\b", re.I)                       # "took over the newsletter and also looks after the till"
WITH_ITS_PARTICLE = re.compile(r"(?:looks after|takes (?:care of|part in|over)|deals with|helps (?:with|out)|cares for|works (?:on|with)|fills in|hands out|sets up|picks up|makes sure)\b", re.I)
PREPOSITIONS = r"(?:in|on|at|for|with|from|to|of|by|into|about|under|over|through|between|across|against|during|after|before|as)"
PREPOSITION = re.compile(rf"\b{PREPOSITIONS}\b", re.I)
A_THING_ACTS = re.compile(r"\b(?:that|which|where|whose|so|because|when|while|until|if)\b", re.I)                      # "a tool that reads invoices and sent reminders"
DONE_TO_A_THING = re.compile(rf"\w\s+(?:\w+ed|built|made|written|drawn|run|led|held|sold|taught|given|kept|won|sung)\s+(?:back\s+|up\s+|out\s+)?{PREPOSITIONS}\b", re.I)   # "an app built by three students"
OF_ITS_OWN = rf"(?:the|an?|its|their|his|her|our|my|two|another|\d[\d,.]*%?|[€£$]\d[\d,.]*|{qty.WORDS})\s+(?!half\b)"
A_NEW_THING = re.compile(OF_ITS_OWN, re.I)
LISTED = re.compile(rf"{OF_ITS_OWN}(?:(?!{PREPOSITIONS}\b|which\b|that\b|who\b)[\w'’-]+\s*){{1,4}}(?:,\s+(?:and\s+)?|\s+and\s+){OF_ITS_OWN}", re.I)            # "the docs and the tests"
ITS_OWN_SUBJECT = re.compile(r"\w+\s+(?:[\w-]+\s+){1,3}?(?:fell|rose|grew|dropped|went|came|was|were|became|doubled|halved|tripled|increased|decreased|improved|stayed|now)\b", re.I)    # "returned parcels fell"
REFERS_TO_ONE = re.compile(r"\b(?:it|its|this|there|one)\b", re.I)
REFERS_TO_MANY = re.compile(r"\b(?:them|their|they|those|these|both)\b", re.I)
ONE_THING = re.compile(r"\b(?:the|an?|my|our|another)\s+\w+", re.I)
MANY_THINGS = re.compile(r"\b(?!this\b|its\b|his\b|was\b|has\b|does\b|plus\b|across\b|always\b)\w{2,}[^\Ws]s\b|\b(?:people|children|men|women|staff)\b", re.I)
SEASON = re.compile(r"(?:summer|winter|december|september|october|november|easter|other|order|paper|water|number|centre|center)\b", re.I)
NO_ACTION = re.compile(r"(?:including|using|during|according|regarding|morning|evening|spring|string|thing|nothing|anything|something|everything|clothing|wedding|housing|working|remaining|following|existing|ongoing|"
                       r"outstanding|missing|living|king|ring|wing)$", re.I)
# "Teaching materials" are things and "teaching 14 pupils" is work. What follows tells which.
ALSO_A_THING = re.compile(r"(?:training|building|meeting|painting|engineering|marketing|engraving|landing|parking|lighting|heating|cooking|cleaning|teaching|testing|planning|accounting|banking|catering|gardening|knitting|"
                          r"sewing|swimming|reading|writing|programming|networking|scheduling|reporting|fundraising|onboarding|nursing|purchasing|advertising|understanding)$", re.I)
PAST_OF_ING = {"making": "made", "running": "ran", "writing": "wrote", "building": "built", "leading": "led", "teaching": "taught", "bringing": "brought", "taking": "took", "giving": "gave", "selling": "sold", "growing": "grew",
               "winning": "won", "holding": "held", "keeping": "kept", "getting": "got", "setting": "set", "putting": "put", "doing": "did", "going": "went", "coming": "came", "becoming": "became", "finding": "found", "seeing": "saw",
               "speaking": "spoke", "sending": "sent", "spending": "spent", "driving": "drove", "drawing": "drew", "singing": "sang", "choosing": "chose", "beating": "beat", "rising": "rose", "falling": "fell", "paying": "paid",
               "saying": "said", "losing": "lost", "lending": "lent", "cutting": "cut", "having": "had", "being": "was", "feeding": "fed", "buying": "bought", "catching": "caught", "digging": "dug", "throwing": "threw", "riding": "rode",
               "hitting": "hit", "leaving": "left", "standing": "stood", "wearing": "wore", "overseeing": "oversaw", "rebuilding": "rebuilt", "rewriting": "rewrote", "knowing": "knew", "sweeping": "swept", "binding": "bound",
               "laying": "laid", "hanging": "hung", "flying": "flew", "shooting": "shot", "splitting": "split", "shutting": "shut", "lighting": "lit", "weaving": "wove", "breaking": "broke", "swimming": "swam"}
PRESENT_FORM = {"has": "have", "does": "do", "is": "am", "goes": "go"}


# "Looked after the counter, the stock room and the accounts" is about three things that somebody looked after.
WITH_PARTICLE = re.compile(r"(?:(?:look|car|deal|work|tak|took|set|carr|pick|clean|clear|fill|hand|put|help|turn|cut|g[ai]v|keep|kept|sort)\w*)\s+(?:care of|after|for|with|on|up|out|over|together|off|down)\b(?=\s+(?:the|an?|our|my|its|all|both)\b)", re.I)


def _whole_verb(text: str) -> str:
    """The verb a text begins with and what belongs to it: "looked after"."""
    return " ".join(m.group().lower().split()) if (m := WITH_PARTICLE.match(text)) else _word(text)


def _word(text: str) -> str:
    m = re.match(r"[A-Za-z]+(?:-[A-Za-z]+)?", text)
    return m.group().lower() if m else ""


def _action(text: str) -> bool:
    """Whether a text begins with something done: "baking 300 loaves", and not "including two weddings"."""
    word = _word(text)
    return word.endswith("ing") and len(word) > 4 and not NO_ACTION.match(word) and (not ALSO_A_THING.match(word) or bool(A_NEW_THING.match(text[len(word):].lstrip())))


def _told(word: str) -> str:
    """A verb as "I" would use it: "reaching" as "reached" and "takes" as "take"."""
    if word.endswith("ing"):
        return PAST_OF_ING.get(word) or (f"{word[:-4]}ied" if re.search(r"[^aeiou]ying$", word) else f"{word[:-3]}ed")
    if word in PRESENT_FORM:
        return PRESENT_FORM[word]
    if _past(word) or not word.endswith("s") or word.endswith("ss"):
        return word
    return f"{word[:-3]}y" if word.endswith("ies") else word[:-2] if word.endswith(("ches", "shes", "sses", "xes")) else word[:-1]


def _verb(after: str, joint: str, before: str, today: bool) -> str:
    """The verb a new claim begins with, or nothing. `today` means that the line speaks in the present: "who takes calls and orders the stock"."""
    m = ADVERB.match(after)
    today, after = today or bool(m and STILL_DOES.search(m.group())), after[m.end():] if m else after
    word = _word(after)
    rest = after[len(word):]
    has_object = bool(A_NEW_THING.match(rest.lstrip()) or re.match(r"\s+(?:it|them|these|those)\b", rest))
    if not word or not rest.strip(" .") or re.match(r"\s+by\b", rest):
        return ""
    if word == "was" and re.match(r"\s+(?:then\s+|later\s+)?\w+(?:ed|en|un|de)\b", rest):       # "and was promoted to shift lead"
        return word
    if _past(word):
        if ITS_OWN_SUBJECT.match(after):
            return ""
        # "An app, tested on Android" and "a script, left undeployed" say what was done to the thing.
        a_list = joint != "," or has_object or bool(re.match(r"\s+(?!and\b|un)[^,;]*?(?:,|\s+and)\s+(?:and\s+)?[a-z]+", rest) and any(_past(w) for w in re.findall(r"(?:,|\band)\s+(?:and\s+)?([a-z]+)", rest)))
        return word if a_list and (has_object or not DONE_TO_A_THING.search(before)) else ""
    if today and word.endswith("s") and (has_object or WITH_ITS_PARTICLE.match(after) or word in ACTION and not re.match(rf"\s+(?:and|or|{PREPOSITIONS})\b", rest)):
        return word
    doing = before[m.end():].lstrip() if (m := A_ROLE_DOING.match(before)) and _names_a_job(m.group()) else before          # "Shop assistant covering the till and setting up the stall"
    return word if _action(after) and (joint.startswith(",") or _action(doing)) else ""


def _role(text: str) -> bool:
    text = re.sub(r"^(?:an?|the)\s+", "", text, flags=re.I)
    return _names_a_job(text[m.end():] if (m := OF_A_PERSON.match(text)) else text) and not SEASON.match(text) and (bool(m) or not _past(_word(text)))


def _goes_with(before: str, after: str) -> bool:
    """Whether "the search page" in "wrote the parser and the search page" is another thing the verb acts on.

    In "wrote reports for the manager and the board" it is another reader. Only "in Go and the map in React", where both
    halves are built alike, shows which of the two is meant.
    """
    words, clause = before[len(_whole_verb(before)):].lstrip(" -"), re.split(r",|\s(?:and|but|plus)\s", after, maxsplit=1)[0]
    used, there = PREPOSITION.findall(words.lower()), PREPOSITION.findall(clause.lower())
    return not PREPOSITION.match(words) and (not used or used[-1:] == there[:1] or used == there)


def _own_verb(after: str) -> bool:
    """"88% of the parents preferred the new version" is no second thing that somebody redid."""
    clause = re.split(r",|\s(?:and|but|plus)\s", after, maxsplit=1)[0]
    return any(_past(m.group().lower()) and not re.match(r"\s+by\b", clause[m.end():]) for m in re.finditer(r"[A-Za-z]+", clause))


def _pieces(line: str, a: int, b: int) -> list[Piece]:
    """Where one sentence of a line can be cut."""
    first = _word(line[a:b])
    out, piece, verb = [], Piece(a, b, today=first in PRESENT and first.endswith("s")), _whole_verb(line[a:b]) if _past(first) and not _role(line[a:b]) else ""
    for m in BREAK.finditer(line, a, b):
        before, after, joint = line[piece.start:m.start()], line[m.end():b], m.group().strip().lower()
        if m.start() < piece.start or A_THING_ACTS.search(before) or re.search(r"\bbetween\b(?:(?!\band\b)[^,])*$", before) or len(before.split()) < 2 and not joint.endswith("who"):
            continue
        if piece.start == a and (setting := A_SETTING.match(line[a:b])):         # "As a volunteer, taught 14 pupils and ran the library"
            if m.end() <= a + setting.end():
                verb = _whole_verb(line[a + setting.end():b]) if _past(_word(line[a + setting.end():b])) else ""
                continue
            before = line[a + setting.end():m.start()]
        again = ""
        if joint.endswith("who"):
            new = _word(after[n.end():] if (n := ADVERB.match(after)) else after)
            today = not _past(new)
            if verb or not _role(before) or today and not new.endswith("s"):
                continue            # "supported the chef who wrote the menu"
        else:
            new = _verb(after, joint, before, piece.today)
            today = bool(new) and not _past(new) and (piece.today or new.endswith("s"))
            if not new and verb and not piece.today and A_NEW_THING.match(after) and (joint != "," or LISTED.match(after)) and _goes_with(before, after) and not _own_verb(after):
                again = verb
            if not new and not again and (verb or not _role(before) or not _role(after)):
                continue
        out.append(piece._replace(end=m.start()))
        piece, verb = Piece(m.end(), b, again, today), again or new and _whole_verb(after[n.end():] if (n := ADVERB.match(after)) else after)
    return [*out, piece]


def _in_one_breath(one: str, other: str, said: str) -> bool:
    """Whether the record lists two things side by side: "counter, stock room, deliveries"."""
    a, b = (rf"{re.escape(_head(text).rstrip('s'))}s?" for text in (one, other))
    between = r"(?:\s*,\s*(?:and\s+)?|\s+(?:and|&)\s+)(?:the\s+|our\s+|my\s+|an?\s+)?(?:[\w-]+\s+)?"
    return len(a) > 4 and len(b) > 4 and any(re.search(rf"\b{x}(?:{between}[\w-]+){{0,3}}?{between}{y}\b", said, re.I) for x, y in ((a, b), (b, a)))


def _points_back(claim: str) -> bool:
    """"Presented it to the board" needs the claim before it. "Guided 200 guests to their seats" does not."""
    return any((m := pronoun.search(claim)) and not named.search(claim[:m.start()]) for pronoun, named in ((REFERS_TO_ONE, ONE_THING), (REFERS_TO_MANY, MANY_THINGS)))


def _sentence(text: str, piece: Piece, said: str) -> str:
    if piece.carried:
        verb, _, particle = piece.carried.partition(" ")
        return f"I {_told(verb)}{f' {particle}' if particle else ''} {text}"
    if text.startswith("was "):
        return f"I {text}"
    lead = m.group() if (m := ADVERB.match(text)) else ""
    rest = text[len(lead):]
    word = _word(rest)
    if piece.today or _action(rest) or lead and _past(word):
        told = re.sub(r"^(\s+and\s+)([a-z]+ing)\b", lambda m: m[1] + _told(m[2]), rest[len(word):])       # "sorting and handing out parcels"
        return f"I {lead.lower()}{_told(word)}{told}"
    return with_subject(f"{text[:1].upper()}{text[1:]}", said=said)


def parts(line: str, said: str = "") -> list[Part]:
    """The claims in a line, in order. `said` is the record, which can show whether a word names a person or a thing."""
    out: list[Part] = []
    for a, b in sentences(line):
        pieces: list[Piece] = []
        for piece in _pieces(line, a, b):
            if pieces and piece.carried and _in_one_breath(line[pieces[-1].start:pieces[-1].end].strip(" ,;.").rsplit(",", 1)[-1], line[piece.start:piece.end].strip(" ,;."), said):
                pieces[-1] = pieces[-1]._replace(end=piece.end, listed=True)
            else:
                pieces.append(piece)
        for piece in pieces:
            words = line[piece.start:piece.end].strip(" ,;")
            if piece.listed and not re.search(r"\sand\s", words.rsplit(",", 1)[-1]):
                words = re.sub(r",\s+(?=[^,]*$)", " and ", words)          # the last thing on the list was cut off
            text = _sentence(words, piece, said)
            if out and _points_back(words):
                text = f"{out[-1].text.rstrip('.')}. {text}"
            out.append(Part(piece.start, piece.end, text))
    return out
