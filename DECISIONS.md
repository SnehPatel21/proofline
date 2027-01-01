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

How v0.2 and v0.3 did under these rules is in decisions 14 and 15.

## 2. A check may object. Only a number check may refute. None may approve

Checks that match wording understood the trades their author knew. On 78 true lines from kitchens, farms, wards and
choirs, the checks of v0.1 refused 40. "Won back lapsed donors by phone" was refuted because the record shows no award.

Finding nothing wrong is not proof either. So a wording check can only raise a doubt, and decision 4 says who settles
it. A number, date or unit check does arithmetic, and it may refute, but only when nothing is left open: the same thing
counted, the same period, the same unit, no denial, and no other figure that would fit. Over the 31,484 supported claims
in VitaminC's development file, the number checks alone now refute 17 ([runs/sweep.json](runs/sweep.json)). In most of
those the label or the figure in the data is wrong, such as "$10000000 million".

*This would change if* a wording check could show on fresh data that its refusals are right as often as a number
check's.

## 3. A model that was trained for the question reads the claim

"Does this text follow from these documents?" is a task of its own. IBM's Granite Guardian 4.1 (8B, Apache 2.0) was
trained for it and fits on a desktop card. The general 4B model that writes the résumé versions is worse at it, and the
report shows both in the same place. The chat model still writes, picks tools and serves as the one-prompt baseline.

The grounding model's word is not enough. An approval counts only when a sentence it copied really is in a cited source,
compared word by word, and what the site shows is always cut from the source.

*This would change if* a smaller model, or one that runs in a browser, did as well on fresh data.

## 4. An approval has to get past three more questions

"Led" for "took part in" follows closely enough to pass the first reading. So every approved résumé line is asked again:
does it say more than the documents do? In the development data 11 false lines got past the first reading. This question
stopped 8 of them, and with them 4 of 164 true ones.

The second comes up only when a check has raised a doubt. Shortly before the release, the gate (decision 11)
stopped v0.2 over "New form saves five hours a week". The record calls that an expectation and says the form has not
launched. A check had noticed. The model was never told, approved the line twice, and the program noted the doubt as
cleared. Now the model gets the doubt in the words of the check, and the line passes only if the record settles it. That
stopped 2 of the 3 false lines that were left and no true one. Asked about every doubt in the development data, the
model upheld 105 of 107 justified ones and dropped 14 of 17 mistaken ones.

The third is new in v0.3. True claims around a false one carry it past the model. "Wrote the route finder in Go and the
map in React for a cycling app …" was approved although Hana wrote the map. So an approved line is cut where a new claim
plainly begins, and every claim is read once more by itself. On 40 long lines this stopped 32 of 32 false ones, against
27 without it, and cost one of 8 true ones. On 40 more, written before anybody looked, it changed nothing.

The report shows what the system does without each of them.

## 5. Unnamed work belongs to the person who wrote the notes, and this is shown

People write "the cache serves 60% of requests" and don't add that they built it. A strict reader refuses every such
line, and then the tool is useless. If the record names nobody and the model objects, it is asked once more with
"someone" as the subject. That the applicant did it is then shown on the claim as an assumption. If the record names
somebody else, or a check has a doubt, nothing is assumed.

This is where v0.2 made its worst mistake. It knew other people by a list of jobs, and a landlady was not on it. So "The
landlady baked the cake" seemed to name nobody, and "Baked the cake" was approved. Neither fresh set had shown it. Now
the subject of the sentence decides. Of 17 such lines v0.2 approved 8 and v0.3 none.

## 6. Conflict or gap is a weaker verdict than yes or no

The grounding model says whether a claim follows. It cannot say whether the record rules the claim out or is only
silent. A small inference model reads the explanation and decides. On 139 refusals from development data it was right
107 times. Calling everything a conflict would be right 98 times. Letting the small model read the sources itself gave
94, and combinations gave at most 111, which is within the noise, so none was adopted. For v0.3 the question was asked
again, over 221 refusals: 184 were right, and eight more signals did not help. A refusal is reliable. Its kind is a
hint.

## 7. Tried and left out

- **Refusing an approval that admits a gap in its own explanation.** The model once wrote "the vet performed the
  caesareans, not the applicant" and approved the line. Looking for such admissions would have stopped 3 of 10 false
  approvals and 10 of 227 true ones.
- **Letting the parts overrule a refusal.** A line could also pass when every claim in it passes by itself. Over 67
  refused long lines that would have saved one of 4 true ones and let none of 63 false ones through. One line is not
  worth a second way to approve.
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

The HTTP service stores runs and nothing that a person types: not in the database, not in the reply cache, not in the
log. The command line keeps model replies on disk, so that a run can be repeated for free. The examples are invented,
and real documents should stay out of a development tool.

## 14. v0.2 is published with its mistakes

After it was frozen, v0.2 met 80 new cases and 200 claims by other people. On the first 80 fresh cases, whose failures
had shaped it, it gets 78 right. On the new 80, written on the same plan, it got 66.

It did better than the single prompt, mostly because it keeps more true claims. The harder comparison is the grounding
model alone, asked one question. That got 62 of the 80 right, against 66 for the whole system, and 163 of the 200,
against 160. On claims about Wikipedia the checks around the model added nothing.

They stay for three reasons. On the résumé and plant pairs there were 2 false approvals with them and 5 without. What
they refute can be worked out again by hand. And they are the only part that runs in a browser without a model.

*This would change if* the next fresh set showed no gain on résumé lines either. Then they should go.

Five mistakes from the two sets were left open. With them fixed, the published figures would have described another
program than the one in this repository, so they became the work list of v0.3.

## 15. v0.3 learned what it was shown, and nothing more

v0.2 got two of the examples in the task wrong, and it failed on lines that make several claims. v0.3 was built with
both. It takes long lines apart (decision 4), reads from the sentence who did something (decision 5), asks whether two
facts belong together ("Rewrote a game's parser in Rust", when Rust was only learned), and lets code compare figures
before the model reads them. On the lines it was built with, that looks like a success. On new ones it does not:

| Set | v0.2: right | v0.2: false approved | v0.3: right | v0.3: false approved |
| --- | ---: | ---: | ---: | ---: |
| Joined facts, built with | 72/100 | 9/50 | 95/100 | 0/50 |
| Long lines, built with | 32/44 | 4/22 | 36/44 | 0/22 |
| Third fresh set | 70/80 | 0/41 | 70/80 | 0/41 |
| Aimed set, new | 51/60 | 1/30 | 50/60 | 1/30 |
| Claims by other people, second sample | 165/200 | 12/100 | 165/200 | 12/100 |

On the locked test, opened once for each version, both got 44 of 48 right and approved 1 of 24 false claims.

The third fresh set repeats the plan of the older ones and might have missed the gain. So the aimed set was written,
also after the freeze, with nothing but the kinds of line that v0.3 was changed for. The gain is not there either. A new
mistake is: v0.3 refutes "under a minute" when the record says 48 seconds. It also takes longer, because every claim of
a long line is read again.

**The rule from decision 14 applies.** It said that the checks around the model should go if the next fresh set showed
no gain on résumé lines. Over the 116 new résumé lines the whole system and the grounding model alone each got 99 right.
With the checks 1 of 58 false lines was approved and 49 of 58 true ones were kept, without them 3 and 51. Two false
approvals fewer would be worth having, but a difference of two can be chance, and two more true lines were refused for
it. That is no gain anybody could show.

The claims by other people point the other way, but only weakly. There 165 of 200 were right with the checks and 158
without, and 12 false claims were approved either way. Chance alone gives a lead like that one time in seven. It does
not save the checks, but because of it the next version tries them again one by one.

At least four of those 12 claims say just what their passage says ("Mr. A-Z is Jason Mraz's second album"). The labels
stay as their authors set them.

- The next version starts from the grounding model alone for résumé lines. A check comes back when it helps on lines
  nobody has read, and not before.
- v0.3 still has them, because without them it would be another program than the one that was measured. The model alone
  is a row of its own in the report, and `--approach C-reader-only` runs it.
- For plant tools the checks stay. There they decide the result: 40 of 40 calls right with them and 17 without.

*This would change if* a set written by somebody else showed that the checks catch what the model lets through.

## 16. A limit is a set of values

A reviewer from outside broke v0.3 with one line. The record says "at least 40 support tickets per week", the line says
"exactly 30", and the number check answered *Number checks out*. It had compared the two numbers and never asked which
one was a limit. No fresh set had shown it, because its author had not thought of it either.

Now an amount is the set of values it allows ([bounds.py](src/proofline/bounds.py)). "At least 40" is [40, ∞) and "more
than 40" is (40, ∞). There are three answers and no exceptions:

- the record's set lies inside the claim's: supported
- the two have no value in common: contradicted
- anything else: not enough evidence

`proofline boundaries` writes every wording of a limit against every other, on both sides of the point where the answer
changes. The expected answers come from counting and not from the code. All 10,920 pairs are right. v0.3 got 9,232, and
744 of its mistakes called something supported that is not.

What language does to numbers needed three conventions. They stand in the tests:

- A plain number may be told with fewer digits: 199 may become 200, and never the other way round. "Exactly" ends this.
- Things that come whole are counted whole: more than 40 people are at least 41.
- "About 40" is a range, and leaving out the "about" is no lie.

The pairs are written with digits. An amount in words can still lose its limit: "under a minute" for 48 seconds is
refuted as in v0.3. It stood in the failure log when v0.4 was frozen, and it was overlooked.

## 17. The scorer has to be tested like the system

The same reviewer read the code that gives the marks for the plant questions, and found it too kind in two places. A
request that is unclear counted as well handled whenever no call was made, even if the assistant asked for the wrong
thing or asked nothing. And a sentence with the right number passed for true when it named the wrong boiler.

Now the question has to be about what is missing, and a sentence has to have the right equipment, measurement, unit, time
and nothing else in it. `proofline planted` takes right answers, plants one mistake in each and shows them to the
scorers. Of 1,197 planted mistakes the old scorers let 404 pass and the new ones none. 70 sentences are left to a person,
because nobody can score "the pressure is normal" with a rule.

With the new marks, v0.3's published figure for the language model alone falls from 17 of 40 calls to 16.

## 18. A release is held to a list that was written first

The gate compared the runs it found. A run that was missing was skipped, and a changed label changed no fingerprint. So
the list comes first now. `proofline manifest` writes down every set with a fingerprint of its cases and one of its
answers, every run and how often it is repeated, the code, the scorer, the models and the prompts
([releases](releases)). It is committed before anything is measured. The gate then works out every score again from the
answers. What is missing, changed, incomplete or made too early blocks the release, and so does a result that nobody
announced.

## 19. Ask for reasons only when they are needed

v0.3 took 23 seconds for the slowest twentieth of its cases, against 13 for v0.2, and got no more of them right. Most of
that time went into follow-up questions about lines that were fine.

The model can answer with one word and say how sure it is, or explain itself, which takes several times as long. The
first reading is always explained, because it has to copy the proof. The follow-ups now get the short answer first. Only
if it is not sure enough does the model explain itself, and a short answer alone never refuses a line. The bars, 99% and
99.9%, come from 1,247 used cases: above them the full answer had never objected, in 0 of 174 single claims, 0 of 17
doubts and 0 of 222 questions about overstatement. On 1,325 used cases the verdicts were the same as with full answers
every time.

The short answer was also tried as a second opinion on the first reading. It is worth nothing there. Of 23 false
approvals on claims by other people it was at least 99.9% sure of 12.

## 20. No complete system on the public site, and a way to ask it all the same

Whoever tests Proofline with a line of their own wants the complete answer. A hosted model costs money and needs an
account. A model that is small enough for a browser would have been the way out, so four of them were tried on 612 used
cases together with the checks. The best got 81% right and approved about one false claim in five. A demo that approves
so easily would show another program, so it was left out.

What there is instead:

- The site says at every answer where it comes from: *live deterministic checks*, *live model verification* or *recorded
  run*.
- An issue on GitHub can hold a claim and its evidence. When the maintainer lets it run, the complete system reads it on
  GitHub's own machine and answers below it. Without a graphics card that takes minutes.
- The Docker image and `proofline serve` run everything on one's own computer.

*This would change if* a small model did as well on fresh data, or if there were a budget for a hosted one with a limit
for each visitor.

## 21. Marks by strangers, without their texts

VitaminC has claims that people wrote. [RAGTruth](https://github.com/ParticleMedia/RAGTruth) has what matters more here:
sentences that language models wrote, in which annotators marked what the source does not carry. The corpus is free, and
the news, web pages and reviews in it belong to others. So this repository holds the place of each sentence, its label
and a fingerprint of the case. The texts stay in a folder that git ignores, and the runs are stored without a word of
them. Whoever builds the sample again can see that it is the same.

## 22. v0.4 is tested better, and it reads no better

v0.4 was frozen, and then three sets were made or drawn that it had never seen:

| Set | v0.3: right | v0.3: false approved | v0.4: right | v0.4: false approved |
| --- | ---: | ---: | ---: | ---: |
| Fourth fresh set | 63/80 | 1/41 | 63/80 | 1/41 |
| Claims by other people, third sample | 172/200 | 5/100 | 172/200 | 5/100 |
| Sentences by AI, marked by people | 102/139 | 14/67 | 106/139 | 15/67 |

On the first two sets the versions agree about every single claim. The bugs that the reviewer found are real, and they are
fixed, but lines like theirs are rare in these sets. Only the generated tests of decision 16 show the difference. On the
third set v0.4 can point at a passage in structured data, where v0.3 found no sentence to copy. That kept four more true
sentences and approved two more false ones, which v0.3 had refused for the wrong reason.

**The target for speed was missed.** The 95th percentile was to fall by 40%. On the fourth fresh set it fell by 27%, and
over all three sets it did not fall. The saving from decision 19 applies to second questions, and 28 of the 80 claims in
our own set needed one, against 4 of 200 and 2 of 139 in the others. The old sets had promised more, because they are
full of lines that raise doubts.

**The rule from decision 15 was not followed.** It said that v0.4 should start from the grounding model alone for résumé
lines. The review came first, and it was about the checks, so v0.4 kept them and repaired them. That leaves the question
open that decision 14 asked, and there are now four sets of our own that were fresh when they were run:

| All four together | Right | False approved | True ones kept |
| --- | ---: | ---: | ---: |
| The whole system | 249/300 | 4/153 | 126/147 |
| The grounding model alone | 245/300 | 12/153 | 122/147 |

Nine false claims were stopped by the checks alone, and one was approved because of them. Chance would do that about one
time in fifty. It is weaker than it sounds, because nobody announced this count before the sets were run. No single set
shows it.

On claims about Wikipedia the checks do something else. Over the three samples 25 of 300 false ones were approved with
the checks and 24 without, so they protect nobody there. But 497 of 600 verdicts are right with them and 483 without. Most
of that comes from the newest sample, 172 against 162, where the model alone refuses more true claims. The model gets the
sums worked out before it answers, and without these notes it is 168.

- The checks stay. For résumé lines and plant tools the reason is that only a third as many false claims get through with
  them.
- The question about overstatement is the first part to go when time or money is short. On the fourth fresh set the
  verdicts are the same without it, and the 95th percentile falls from 10.2 to 5.2 seconds. That is one run each, and the
  repeats of the whole system differ by two seconds. On the two sets before, it had stopped two false claims.
- v0.5 needs a set of résumé lines by another author before it needs another check.

*This would change if* a sealed set by somebody else showed no gain from the checks.
