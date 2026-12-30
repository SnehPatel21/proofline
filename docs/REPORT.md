# Benchmark report

<!-- Written by `proofline report` from the run files. Do not edit it by hand. -->

## Fresh data

N/A. v0.2 has not been run on a set it has never seen.

## Targets

| Target | Measured | Met |
| --- | --- | --- |
| 240 examples reviewed by people | 240 written, 0 checked by a second person | **no** |
| 120 paired scenarios | 120, and 40 more in the sets that came later | yes |
| Three approaches or more | 3, plus 5 versions of Proofline with a part taken out | yes |
| Both halves of a pair right: 85% | N/A | N/A |
| True claims kept: 90% | N/A | N/A |
| False claims approved: none | N/A | N/A |
| Quotes that prove the claim, judged by a person: 95% | N/A | N/A |
| Known form fields right: 95% | 80/80 | yes |
| Consent given without the person: never | 0 times | yes |
| Two browsers | Chromium and Firefox | yes |

## Why there is a v0.2

v0.1 did well on its locked test and then lost to a prompt on pairs that were written after it was frozen.

| Set | System | Right verdicts in each repeat | False claims approved | Cases whose verdict changed |
| --- | --- | ---: | ---: | ---: |
| Locked test | Proofline v0.1 | 43, 43, 43 | 1, 1, 1 | 0 |
| Locked test | One careful prompt | 33, 31, 32 | 1, 1, 0 | 12 |
| Fresh pairs, first set | Proofline v0.1 | 48, 48, 46 | 9, 9, 9 | 2 |
| Fresh pairs, first set | One careful prompt | 61, 54, 57 | 2, 3, 1 | 21 |

## Older sets

The system was built on these, so read them as a regression test and not as a score.

| Set | v0.1: right | v0.1: false approved | v0.2: right | v0.2: false approved | What it was used for |
| --- | ---: | ---: | ---: | ---: | --- |
| Fresh pairs, first set | 48/80 | 9/41 | not run | not run | fresh for v0.1. Its failures shaped v0.2, so for v0.2 it is development data |
| Locked test | 43/48 | 1/24 | not run | not run | opened once with v0.1. For v0.2 it is a second look |
| Validation | 45/48 | 0/25 | not run | not run | used to choose between versions |
| Development | 140/144 | 0/78 | not run | not run | used to write the checks |
| Starter cases | 24/24 | 0/14 | not run | not run | came with the task |

## Plant tools

Not run.

## Forms

On 11 practice forms in Chromium and Firefox, Proofline entered 80/80 known answers correctly, left 18/18 unknown ones to the person, guessed 0, ticked 0 consent boxes and pressed the preview twice 0 times. A script that does not look at the page got 0 of 6 answers across on the form that rebuilds itself. The forms and the assistant share an author.

## Rewriting

Not run.

## What nobody has measured yet

- Agreement between two people on the labels. One author wrote the résumé and plant cases with the help of an AI assistant and labelled them alone. `proofline review sheets` writes blind sheets for a second person.
- Whether a quote really proves its claim, and whether a rewritten line is more useful. Both need people. The sheets are ready.
- Real résumés, real forms and real plant data. None were used.
