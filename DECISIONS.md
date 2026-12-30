# Decisions

What was decided, what it was based on, and what would change it. The first entry is the mistake that changed the most.
Every mistake with its cause, its fix and the neighbour a careless fix would break is in
[evals/failures.json](evals/failures.json), and the site shows them on its Failures page.

## 1. The benchmark flattered the system

Version 0.1 was frozen, and then the locked test was opened once. It got 43 of 48 verdicts right and approved one false
claim. That looked close to finished.

Forty new pairs were then written and labelled before any system saw them. On those 80 cases v0.1 got 46 to 48 right and
approved 9 of 41 false claims. One careful prompt to a small model got 54 to 61 right and approved 1 to 3.

The rules and the 240 cases had the same author. The rules knew how the test was phrased, and where a rule did not
object, matching words were taken for proof. "Built a dashboard in React and its backend in Go" was approved from "I
built the dashboard in React. Omar wrote its backend in Go." The ablation had already said so: switching the language
model off changed the locked test by one case.

Since then:

- Every frozen version meets pairs written after it. The old test is still reported, with this story next to it.
- Another set comes from other people. VitaminC holds claims about Wikipedia that strangers wrote and labelled.
- A set is fresh once. After that it is development data, and the report says so.

How v0.2 did under these rules is in decision 14.

## 2. A check may object. Only a number check may refute. None may approve

Checks that match wording understood the trades their author knew. On 78 true lines from kitchens, farms, wards and
choirs, the checks of v0.1 refused 40. "Won back lapsed donors by phone" was refuted because the record shows no award.

Finding nothing wrong is not proof either. So a wording check can only raise a doubt, and decision 4 says who settles it. A
number, date or unit check does arithmetic, and it may refute, but only when nothing is left open: the same thing
counted, the same period, the same unit, no denial, and no other figure that would fit. Over the 31,484 supported claims
in VitaminC's development file, the number checks alone now refute 17 ([runs/sweep.json](runs/sweep.json)). In most of
those the label or the figure in the data is wrong, such as "$10000000 million".

*This would change if* a wording check could show on fresh data that its refusals are right as often as a number check's.

## 3. A model that was trained for the question reads the claim

"Does this text follow from these documents?" is a task of its own. IBM's Granite Guardian 4.1 (8B, Apache 2.0) was
trained for it and fits on a desktop card. The general 4B model that writes the résumé versions is worse at it, and the
report shows both in the same place. The chat model still writes, picks tools and serves as the one-prompt baseline.

The grounding model's word is not enough. An approval counts only when a sentence it copied really is in a cited source,
compared word by word, and what the site shows is always cut from the source.

*This would change if* a smaller model, or one that runs in a browser, did as well on fresh data.

## 4. An approval has to get past two more questions

"Led" for "took part in" follows closely enough to pass the first reading. So every approved résumé line is asked again:
does it say more than the documents do? In the development data 11 false lines got past the first reading. This question
stopped 8 of them, and with them 4 of 164 true ones.

The other question comes up only when a check has raised a doubt. Shortly before the release, the gate (decision 11)
stopped v0.2 over "New form saves five hours a week". The record calls that an expectation and says the form has not
launched. A check had noticed. The model was never told, approved the line twice, and the program noted the doubt as
cleared. Now the model gets the doubt in the words of the check, and the line passes only if the record settles it. That
stopped 2 of the 3 false lines that were left and no true one. Asked about every doubt in the development data, the
model upheld 105 of 107 justified ones and dropped 14 of 17 mistaken ones.

The report shows what the system does without either question.

## 5. Unnamed work belongs to the person who wrote the notes, and this is shown

People write "the cache serves 60% of requests" and don't add that they built it. A strict reader refuses every such
line, and then the tool is useless. If the record names nobody and the model objects, it is asked once more with
"someone" as the subject. That the applicant did it is then shown on the claim as an assumption. If the record names
somebody else, or a check has a doubt, nothing is assumed.

## 6. Conflict or gap is a weaker verdict than yes or no

The grounding model says whether a claim follows. It cannot say whether the record rules the claim out or is only silent.
A small inference model reads the explanation and decides. On 139 refusals from development data it was right 107 times.
Calling everything a conflict would be right 98 times. Letting the small model read the sources itself gave 94, and
combinations gave at most 111, which is within the noise, so none was adopted. A refusal is reliable. Its kind is a hint.

## 7. Tried and left out

- **Refusing an approval that admits a gap in its own explanation.** The model once wrote "the vet performed the
  caesareans, not the applicant" and approved the line. Looking for such admissions would have stopped 3 of 10 false
  approvals and 10 of 227 true ones.
- **Word overlap as a tie-break.** See decision 1.
- **Retrieval with embeddings.** A case has a handful of short sources, so the whole record fits into the prompt. A
  search step would add a way to miss the deciding sentence.

## 8. Plant tools: answer the request or ask, never something near it

A request such as "the last three night shifts" becomes a short pattern, and only patterns in a table are answered. If a
time word is left over, the operator is asked. The nearest window that can be worked out would look right and be wrong.

[Keel](https://github.com/SnehPatel21/keel) is written in C#, and the checks are in Python. The argument validator is a
port, and both sides answer to the same recorded file: pytest replays 1,768 verdicts against the port, and an xUnit
project replays them against Keel's own source at a pinned revision.

The port found something. Keel's validator promises to refuse rather than to coerce, but a date argument written as
`2026-03-10T23:30:00` is accepted and its time of day is dropped (`DateOnly.TryParse`). The port mirrors this, and a
test will notice when Keel changes it.

Nothing here touches a real plant. The plant, its readings and its clock are invented.

## 9. Forms: read back everything, and never touch consent

There are no fixed waiting times. The assistant waits for the page to stop changing, fills a field, reads it back, and
presses the preview in the same step that confirms every value. Consent boxes, declarations and the final submit button
are recognised and left to the person, whatever the verdict was.

## 10. Little infrastructure

| Left out | Why | What would bring it in |
| --- | --- | --- |
| PostgreSQL | one process writes, and SQLite is enough for that | a second machine that writes |
| A queue and workers | a graphics card answers one question at a time, so one thread is the queue | more than one card, or paying users |
| A server for the public site | the typed checks run in the visitor's browser (Pyodide), and the model's answers are saved runs | a budget for a hosted model |

The part of the package that decides uses Python's standard library only. That is why the same files run on the server
and in the browser.

## 11. One regression blocks a release

A false claim that the last release stopped and this one approves. One is enough, however many other cases got better,
because an approval is the only verdict that nobody looks at again. `proofline gate` checks this on every push. It also
refuses results that were made by other code, with unsaved changes or on other cases.

The gate reads only the sets that may be used for tuning. A gate needs cases one is allowed to fix.

## 12. What a number has to come with

Counts first. Percentages come with a 95% interval (Wilson). An answer the model failed to give counts as wrong and has
its own column. Language models get three repeats with different seeds. A figure nobody has measured says N/A.

## 13. What is kept

The HTTP service stores runs and nothing that a person types: not in the database, not in the reply cache, not in the log.
The command line keeps model replies on disk, so that a run can be repeated for free. The examples are invented, and real
documents should stay out of a development tool.

## 14. v0.2 is published with its mistakes

After it was frozen, v0.2 met 80 new cases and 200 claims by other people. On the first 80 fresh cases, whose failures
had shaped it, it gets 78 right. On the new 80, written on the same plan, it got 66.

It did better than the single prompt, mostly because it keeps more true claims. The harder comparison is the grounding
model alone, asked one question. That got 62 of the 80 right, against 66 for the whole system, and 163 of the 200,
against 160. On claims about Wikipedia the checks around the model added nothing.

They stay for three reasons. On the résumé and plant pairs there were 2 false approvals with them and 5 without. What
they refute can be worked out again by hand. And they are the only part that runs in a browser without a model.

*This would change if* the next fresh set showed no gain on résumé lines either. Then they should go.

Five mistakes from the two sets are open in the failure log. With them fixed, the published figures would describe
another program than the one in this repository, so they are the work list of the next version. The first item: where
code has compared two figures, a model must not compare them again. The grounding model wrote that one DVD "directly
contradicts" less than two.
