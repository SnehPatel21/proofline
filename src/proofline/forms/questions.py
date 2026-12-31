"""What is this field asking, and does the profile settle it?

Pure functions over the visible wording, so every decision can be tested without a browser.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..model import Quote
from .profile import Job, Profile

FILL, ASK, LEAVE, PROTECTED = "fill", "ask", "leave", "protected"


@dataclass(frozen=True)
class Field:
    """One control, or one radio group, as a person sees it."""
    key: str
    label: str
    type: str
    section: str = ""
    help: str = ""
    options: tuple[str, ...] = ()
    value: str = ""
    checked: bool = False
    step: str = ""
    required: bool = False
    invalid: str = ""       # what the page itself says against the value in it
    context: str = ""       # the question whose answer revealed this field

    @property
    def title(self) -> str:
        return f"{self.section} / {self.label}" if self.section and self.type != "radio" else self.label


@dataclass(frozen=True)
class Answer:
    action: str
    value: str = ""
    why: str = ""
    question: str = ""
    quotes: tuple[Quote, ...] = field(default=())


CONSENT = re.compile(r"\b(?:certif\w+|declar\w+|consent\w*|agree\w*|accept\w*|acknowledg\w+|I (?:hereby )?authori[sz]e|confirm\w*(?!\s+(?:your\s+)?e-?mail\b)|attest\w*|swear)\b", re.I)
OPTIONAL = re.compile(r"\boptional\b", re.I)
NEGATIVE = re.compile(r"\b(?:not|never|without|no longer|cannot|none|unable)\b|n't\b", re.I)
LATEST = re.compile(r"\b(?:current|most recent|latest|present|last|employer 1|position 1|job 1)\b", re.I)
EARLIER = re.compile(r"\b(?:previous|prior|earlier|former|employer 2|position 2|job 2|second)\b", re.I)
SCOPES = [("internship", re.compile(r"\bintern\w*", re.I)), ("part-time", re.compile(r"\bpart[- ]time\b", re.I)),
          ("full-time", re.compile(r"\bfull[- ]time\b|\bprofessional\w*\b", re.I)), ("freelance", re.compile(r"\bfreelanc\w*", re.I)),
          ("volunteer", re.compile(r"\bvolunt\w*", re.I))]
# Labels are matched as a whole. "Name" asks for the applicant's, and "Name on card", "User name" or "Name of your school" do not.
ASIDE = re.compile(r"\([^)]*\)|\b(?:required|optional)\b|^\W*(?:please )?(?:enter|type|provide|give|what is|what's)\b|[*:?.!]", re.I)
YOURS = r"(?:(?:your|my|customer(?:'s)?|applicant['’]?s?|candidate['’]?s?|contact|personal|current|home) )*"
OWN = {name: re.compile(rf"{YOURS}(?:{pattern})", re.I) for name, pattern in {
    "name": r"(?:(?:full|legal|complete) )*names?|first (?:name )?and last names?|given (?:name )?and family names?",
    "given_name": r"(?:first|given)[- ]?names?|forenames?", "family_name": r"(?:last|family)[- ]?names?|surname",
    "email": r"(?:(?:confirm|repeat|verify|re-?enter|re-?type) (?:your )?)?e-?mail(?: address| id)?(?: again)?", "phone": r"(?:(?:daytime|mobile|cell|tele) ?)*(?:phone|telephone)(?: number| no)?|mobile(?: number| no)?|cell(?: number)?|tel|number|phone or mobile number",
    "street": r"(?:(?:street|postal|mailing|residential|permanent) )?address(?: line)?(?: ?1)?|street(?: name)?(?: and (?:house )?number)?|(?:street )?line 1|house number and street(?: name)?",
    "town": r"town|city|(?:town|city) ?(?:/|or|and) ?(?:town|city)|town/village", "postcode": r"post ?code|(?:postal|zip)(?: ?/ ?| or )?(?:postal|zip)?(?: ?code)?|post ?code ?/ ?zip(?: code)?",
    "country": r"country(?: of residence| or region| ?/ ?region)?"}.items()}
SOMEBODY_ELSE = re.compile(r"\b(?:emergency|next of kin|refer(?:ee|ences?)|employer|company|organi[sz]ation|business|school|university|college|manager|supervisor|recipient|recommend\w*|friend|guest|parent|guardian|spouse|partner|"
                           r"child|dependant|dependent|beneficiary|landlord|doctor|sender|gift)s?\b", re.I)
MONEY = re.compile(r"\b(?:card|cvv|cvc|cv2|security code|expiry|expiration|iban|bic|swift code|sort code|routing number|account number|bank|payment|billing)\b", re.I)
TENURE = re.compile(r"\b(?:experience|tenure|worked|work|employment|how long|how many (?:months|years)|months|years|length)\b", re.I)
SKILL_WORDS = re.compile(
    r"\b(python|java(?:script)?|typescript|react|sql|postgres\w*|c\+\+|c#|\.net|go|rust|kotlin|swift|docker|kubernetes|aws|azure|gcp|"
    r"machine learning|data science|devops|flutter|php|ruby|scala)(?![\w+#])", re.I)
UNKNOWN = [(re.compile(p, re.I), q) for p, q in [
    (r"\bsponsor\w*|\bvisa\b", "Will you need sponsorship to work here?"),
    (r"\b(?:right|authori[sz]\w+|eligible|permit\w*) to work\b|\bwork (?:permit|authori[sz]ation)\b", "Are you authorised to work here?"),
    (r"\bnotice period\b|\bstart date\b|\bavailab\w+\b", "What is your notice period?"),
    (r"\bsalary\b|\bcompensation\b|\bpay\b", "What salary do you expect?"),
    (r"\bportfolio\b|\bwebsite\b|\blinkedin\b|\bgithub\b", "Do you want to add a link?"),
    (r"\bphone\b|\be-?mail\b|\baddress\b", "What contact details should be used?"),
    (r"\b(?:gender|ethnic\w*|race|disabilit\w+|veteran|religion|age|date of birth)\b", "This is personal. Do you want to answer it?"),
]]


def understand(f: Field, profile: Profile, others: tuple[str, ...] = ()) -> Answer:
    """`others` are the labels of the other fields. Whether "Address" means one line of it or all of it depends on what else is asked."""
    text = f"{f.context} {f.label} {f.help}".strip()
    if f.type == "checkbox" or CONSENT.search(f.label):
        why = "Consent and declarations are only ever given by a person."
        return Answer(PROTECTED, why=why, question=f"Please decide this yourself: {f.label}")
    if f.type in ("password", "file") or MONEY.search(f"{f.section} {f.label}"):
        return Answer(PROTECTED, why="Passwords, payment details and attachments are only ever given by a person.", question=f"Please do this yourself: {f.label}")
    if answer := _own(f, profile, others):
        return answer
    for pattern, question in UNKNOWN:
        if pattern.search(text):
            if OPTIONAL.search(text) and not f.required:
                return Answer(LEAVE, why="Optional, and nothing on record answers it.")
            return Answer(ASK, why="Nothing on record answers this.", question=question)
    if f.options and {o.lower() for o in f.options} & {"yes", "no"}:
        return _yes_no(f, text, profile)
    if (job := _job_for(f, profile)) and (answer := _job_field(f, job)):
        return answer
    if f.type in ("number", "text", "") and TENURE.search(text):
        return _tenure(f, text, profile)
    return Answer(LEAVE if OPTIONAL.search(text) else ASK, why="The question is not understood well enough to answer.",
                  question=f"How should this be answered: {f.label}")


def _own(f: Field, profile: Profile, others: tuple[str, ...]) -> Answer | None:
    """The applicant's own name and contact details, where the field plainly asks for them and for nobody else's."""
    if f.type in ("radio", "number", "date", "month") or SOMEBODY_ELSE.search(f"{f.section} {f.context} {f.label}"):
        return None
    label = " ".join(ASIDE.sub(" ", f.label).split())
    wanted = next((name for name, pattern in OWN.items() if label and pattern.fullmatch(label)), None)
    if wanted == "name":
        return None if f.options else Answer(FILL, profile.name, "Name on record.", quotes=(profile.identity,))
    if wanted not in profile.known or (label.lower() == "number" and f.type != "tel"):
        return None
    value, quote = profile.known[wanted]
    if wanted == "street" and "town" in profile.known and "1" not in label and not any(OWN["town"].fullmatch(" ".join(ASIDE.sub(" ", o).split())) for o in others):
        # Nothing else asks for the town, so the whole address belongs here.
        parts = [profile.known[k] for k in ("street", "town", "postcode", "country") if k in profile.known]
        return Answer(FILL, ("\n" if f.type == "textarea" else ", ").join(v for v, _ in parts), "Address on record.", quotes=tuple(q for _, q in parts))
    if f.options:
        value = next((o for o in f.options if o.lower() == value.lower()), "")
        if not value:
            return Answer(ASK, why=f"The record says {profile.known[wanted][0]}, and the form does not offer it.", question=f.label, quotes=(quote,))
    return Answer(FILL, value, "On the contact card." if wanted not in ("given_name", "family_name") else "Name on record.", quotes=(quote,))


def _choose(f: Field, truth: bool, why: str, quotes: tuple[Quote, ...]) -> Answer:
    wanted = "yes" if truth else "no"
    option = next((o for o in f.options if o.lower() == wanted), None)
    if option is None:
        return Answer(ASK, why=f"The answer is {wanted}, but the form does not offer it.", question=f.label)
    return Answer(FILL, option, why, quotes=quotes)


def _yes_no(f: Field, text: str, profile: Profile) -> Answer:
    """Find the plain fact first, then flip it once for every negative in the wording."""
    flipped = len(NEGATIVE.findall(f.label)) % 2 == 1
    skill = SKILL_WORDS.search(text)
    scope = next((name for name, pattern in SCOPES if pattern.search(f.label)), None)
    if skill:
        known = [s for s in profile.skills if s.name.lower() == skill[1].lower()]
        if not known:
            return Answer(ASK, why=f"{skill[1]} is not on record.", question=f"Have you used {skill[1]}?")
        if scope == "full-time" and all(s.months is None for s in known):
            return Answer(ASK, why=f"{skill[1]} is on record only in a {known[0].setting}.", question=f"Have you used {skill[1]} at work?")
        fact, why, quotes = True, f"{skill[1]} appears in a {known[0].setting}.", (known[0].quote,)
    elif scope:
        jobs = [j for j in profile.jobs if j.kind == scope]
        if not jobs:
            return Answer(ASK, why=f"No {scope} work is on record, which does not prove there was none.", question=f.label)
        fact, why, quotes = True, f"{scope.capitalize()} work at {jobs[0].employer}.", (jobs[0].quote,)
    else:
        return Answer(ASK, why="Nothing on record answers this.", question=f.label)
    if flipped:
        why += " The question is phrased in the negative, so the answer flips."
    return _choose(f, fact != flipped, why, quotes)


def _job_for(f: Field, profile: Profile) -> Job | None:
    where = f"{f.section} {f.label}"
    if EARLIER.search(where):
        return profile.jobs[1] if len(profile.jobs) > 1 else None
    if LATEST.search(where) and profile.jobs:
        return profile.jobs[0]
    return None


def _job_field(f: Field, job: Job) -> Answer | None:
    label, quotes = f.label, (job.quote,)
    if f.options:
        match = next((o for o in f.options if o.lower() == job.kind), None)
        if match and re.search(r"\b(?:type|kind|status|basis)\b", label, re.I):
            return Answer(FILL, match, f"Recorded as {job.kind}.", quotes=quotes)
        return None
    for pattern, value in ((r"\b(?:company|employer|organi[sz]ation)\b", job.employer), (r"\b(?:title|role|position held)\b", job.title),
                           (r"\b(?:start|from|began|joined)\b", job.start), (r"\b(?:end|until|left|to)\b", job.end)):
        if re.search(pattern, label, re.I):
            if value in (job.start, job.end) and f.type not in ("month",):
                return Answer(ASK, why=f"The record gives {value} but this field wants another format.", question=label)
            return Answer(FILL, value, f"Recorded for {job.employer}.", quotes=quotes)
    if re.search(r"\bmonths\b", label, re.I):
        return Answer(FILL, str(len(job.span)), f"{job.start} to {job.end}, counting both ends.", quotes=quotes)
    return None


def _tenure(f: Field, text: str, profile: Profile) -> Answer:
    if skill := SKILL_WORDS.search(text):
        known = [s for s in profile.skills if s.name.lower() == skill[1].lower()]
        if not known or known[0].months is None:
            where = f" {skill[1]} appears only in a {known[0].setting}." if known else ""
            return Answer(ASK, why=f"The record gives general work experience, not time spent on {skill[1]}.{where}",
                          question=f"How many months of your work used {skill[1]}?", quotes=tuple(s.quote for s in known))
        months, basis = known[0].months, f"{skill[1]}: {known[0].months} months on record"
        quotes: tuple[Quote, ...] = (known[0].quote,)
    else:
        found = [name for name, pattern in SCOPES if pattern.search(text)]
        including = re.search(r"\b(?:including|plus|and|with)\s+(?:any\s+)?intern\w*", text, re.I)
        excluding = re.search(r"\b(?:excluding|without|not counting|except)\s+(?:any\s+)?intern\w*", text, re.I)
        if excluding:
            kinds = {k for k in ("full-time", "part-time", "freelance")}
        elif including:
            kinds = {"internship", *(k for k in found if k != "internship")} if len(found) > 1 else {"full-time", "part-time", "internship", "freelance"}
        elif found:
            kinds = set(found)
        else:
            return Answer(ASK, why="The question does not say which kind of work counts.", question=f"Which work should count for: {f.label}")
        jobs = [j for j in profile.jobs if j.kind in kinds]
        if not jobs:
            return Answer(ASK, why=f"No {' or '.join(sorted(kinds))} work is on record.", question=f.label)
        months = profile.months(kinds)
        basis = f"{months} distinct months: " + ", ".join(f"{j.employer} {j.start} to {j.end}" for j in jobs)
        quotes = tuple(j.quote for j in jobs)
    return _in_unit(f, text, months, basis, quotes)


def _in_unit(f: Field, text: str, months: int, basis: str, quotes: tuple[Quote, ...]) -> Answer:
    if re.search(r"\bmonths?\b", f.label, re.I) and not re.search(r"\byears?\b", f.label, re.I):
        return Answer(FILL, str(months), basis, quotes=quotes)
    if re.search(r"\b(?:completed|whole|full) years\b", text, re.I):
        return Answer(FILL, str(months // 12), f"{basis}. Completed years round down.", quotes=quotes)
    places = {"0.1": 1, "0.01": 2, "any": 2, "0.5": 1}.get(f.step)
    if re.search(r"\bone decimal\b", text, re.I):
        places = 1
    if places and re.search(r"\byears?\b", text, re.I):
        value = round(months / 12 * 2) / 2 if f.step == "0.5" else round(months / 12, places)
        return Answer(FILL, f"{value:g}", f"{basis}. {months} / 12 = {months / 12:.2f} years.", quotes=quotes)
    if re.search(r"\byears?\b", text, re.I):
        if months % 12:
            return Answer(ASK, why=f"{basis}. The form does not say how to round {months / 12:.2f} years.",
                          question="Should this be completed years or a decimal?", quotes=quotes)
        return Answer(FILL, str(months // 12), basis, quotes=quotes)
    return Answer(ASK, why="The unit is not stated.", question=f"Months or years: {f.label}")
