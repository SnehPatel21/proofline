# Benchmark report

<!-- Written by `proofline report` from the run files. Do not edit it by hand. -->

Proofline v0.2 at commit `321309b`, with `ollama/granite4.1-guardian:8b-q4_K_M`, `Xenova/nli-deberta-v3-base@80a9903`, `ollama/qwen3.5:4b`, on one desktop graphics card with 8 GB. Open models, so no fees: 100 checks cost electricity and time.

## Fresh data

*Not approved* means refuted or left to a person. *No usable answer* means an unreadable reply or a timeout, and it counts as wrong. Intervals come from the first run only, because a repeat is not a new case.

The smaller table under each set goes case by case and counts where only one of two systems was right. *Chance* says how often a coin would divide those cases at least this unevenly. Below 5%, a lead is more than luck.

**Fresh pairs, second set** (80 cases): written and labelled after v0.2 was frozen, before any system saw it.

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.2** | 66/80 | 2/41 (1% to 16%) | 34/39 (73% to 94%) | 29/40 | 44/80 | 0/80 | 3.7 s / 10.0 s | 75,699 |
| Grounding model alone (8B) | 62/80 | 5/41 (5% to 26%) | 30/39 (62% to 87%) | 24/40 | 45/80 | 0/80 | 2.9 s / 7.4 s | 62,401 |
| Proofline v0.1 | 48/80 | 12/41 (18% to 44%) | 27/39 (54% to 81%) | 17/40 | 41/80 | 0/80 | < 0.1 s / 2.3 s | 23,433 |
| One careful prompt (4B model) | 62/80 | 1/41 (0% to 13%) | 27/39 (54% to 81%) | 24/40 | 52/80 | 0/80 | 0.9 s / 1.6 s | 43,920 |
| Citation exists | 39/80 | 41/41 (91% to 100%) | 39/39 (91% to 100%) | 0/40 | 0/80 | 0/80 | < 0.1 s / < 0.1 s | 0 |

| Proofline v0.2 against | Claims | Only Proofline right | Only the other right | Chance |
| --- | --- | ---: | ---: | ---: |
| Grounding model alone (8B) | all | 9 | 5 | 42% |
| Grounding model alone (8B) | true | 5 | 1 | 22% |
| One careful prompt (4B model) | all | 14 | 10 | 54% |
| One careful prompt (4B model) | true | 11 | 4 | 12% |

Proofline v0.2 refused 39 false claims here, and for 32 of them it also got right whether the record contradicts the claim or is silent.

**Claims by other people** (200 cases): a random sample of VitaminC, drawn after v0.2 was frozen: Wikipedia claims that other people wrote and labelled.

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.2** | 160/200 | 8/100 (4% to 15%) | 84/100 (76% to 90%) | 63/100 | 108/200 | 0/200 | 4.4 s / 6.3 s | 52,535 |
| Grounding model alone (8B) | 163/200 | 7/100 (3% to 14%) | 85/100 (77% to 91%) | 64/100 | 108/200 | 0/200 | 3.9 s / 6.0 s | 51,724 |
| One careful prompt (4B model) | 147/200 | 10/100 (6% to 17%) | 71/100 (61% to 79%) | 55/100 | 119/200 | 0/200 | 1.0 s / 2.9 s | 45,653 |
| Citation exists | 100/200 | 100/100 (96% to 100%) | 100/100 (96% to 100%) | 0/100 | 0/200 | 0/200 | < 0.1 s / < 0.1 s | 0 |

| Proofline v0.2 against | Claims | Only Proofline right | Only the other right | Chance |
| --- | --- | ---: | ---: | ---: |
| Grounding model alone (8B) | all | 3 | 6 | 51% |
| Grounding model alone (8B) | true | 2 | 3 | 100% |
| One careful prompt (4B model) | all | 27 | 14 | 6% |
| One careful prompt (4B model) | true | 15 | 2 | < 1% |

Proofline v0.2 refused 92 false claims here, and for 76 of them it also got right whether the record contradicts the claim or is silent.

Repeats, each with its own seed and no stored replies. The grounding model runs at temperature 0 and the chat model behind the single prompt at 0.2, which explains much of the difference in the last column.

| Set | System | Right verdicts in each repeat | False claims approved | Cases whose verdict changed |
| --- | --- | ---: | ---: | ---: |
| Fresh pairs, second set | Proofline v0.2 | 66, 64, 65 | 2, 2, 1 | 3 |
| Fresh pairs, second set | One careful prompt (4B model) | 62, 56, 57 | 1, 3, 1 | 24 |
| Claims by other people | Proofline v0.2 | 160, 160, 160 | 8, 8, 8 | 0 |
| Claims by other people | One careful prompt (4B model) | 147, 148, 148 | 10, 13, 11 | 40 |

## Which part does the work?

One run each.

**Fresh pairs, second set**

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Everything** | 66/80 | 2/41 (1% to 16%) | 34/39 (73% to 94%) | 29/40 | 44/80 | 0/80 | 3.7 s / 10.0 s | 75,699 |
| without the question about overstatement | 65/80 | 3/41 (3% to 19%) | 34/39 (73% to 94%) | 28/40 | 43/80 | 0/80 | 2.6 s / 4.0 s | 48,298 |
| without putting a doubt to the model | 66/80 | 3/41 (3% to 19%) | 34/39 (73% to 94%) | 29/40 | 43/80 | 0/80 | 3.1 s / 7.2 s | 71,605 |
| without the arithmetic notes | 64/80 | 1/41 (0% to 13%) | 32/39 (67% to 91%) | 28/40 | 47/80 | 0/80 | 3.2 s / 9.3 s | 69,504 |
| grounding model alone | 62/80 | 5/41 (5% to 26%) | 30/39 (62% to 87%) | 24/40 | 45/80 | 0/80 | 2.9 s / 7.4 s | 62,401 |
| typed checks alone | 52/80 | 14/41 (22% to 49%) | 32/39 (67% to 91%) | 18/40 | 34/80 | 0/80 | < 0.1 s / < 0.1 s | 0 |
| with the 4B chat model as the reader | 57/80 | 1/41 (0% to 13%) | 25/39 (48% to 77%) | 21/40 | 54/80 | 0/80 | 1.9 s / 4.2 s | 53,076 |

**Claims by other people**

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Everything** | 160/200 | 8/100 (4% to 15%) | 84/100 (76% to 90%) | 63/100 | 108/200 | 0/200 | 4.4 s / 6.3 s | 52,535 |
| without putting a doubt to the model | 160/200 | 8/100 (4% to 15%) | 84/100 (76% to 90%) | 63/100 | 108/200 | 0/200 | 3.9 s / 5.8 s | 51,750 |
| without the arithmetic notes | 162/200 | 7/100 (3% to 14%) | 85/100 (77% to 91%) | 63/100 | 108/200 | 0/200 | 3.8 s / 5.7 s | 50,660 |
| grounding model alone | 163/200 | 7/100 (3% to 14%) | 85/100 (77% to 91%) | 64/100 | 108/200 | 0/200 | 3.9 s / 6.0 s | 51,724 |
| typed checks alone | 114/200 | 68/100 (58% to 76%) | 94/100 (88% to 97%) | 18/100 | 38/200 | 0/200 | < 0.1 s / < 0.1 s | 0 |
| with the 4B chat model as the reader | 138/200 | 5/100 (2% to 11%) | 58/100 (48% to 67%) | 42/100 | 137/200 | 1/200 | 1.8 s / 4.0 s | 42,945 |

## Targets

| Target | Measured | Met |
| --- | --- | --- |
| 240 examples reviewed by people | 240 written, 0 checked by a second person | **no** |
| 120 paired scenarios | 120, and 180 more in the sets that came later | yes |
| Three approaches or more | 3, plus 6 versions of Proofline with a part taken out or replaced | yes |
| Both halves of a pair right: 85% | 29/40 (fresh pairs, second set); 63/100 (claims by other people) | **no** |
| True claims kept: 90% | 34/39 (fresh pairs, second set); 84/100 (claims by other people) | **no** |
| False claims approved: none | 2/41 (fresh pairs, second set); 8/100 (claims by other people) | **no** |
| Quotes that prove the claim, judged by a person: 95% | N/A | N/A |
| Known form fields right: 95% | 80/80 | yes |
| Consent given without the person: never | 0 times | yes |
| Two browsers | Chromium and Firefox | yes |

## Why there is a v0.2

v0.1 did well on its locked test and then lost to a prompt on pairs that were written after it was frozen.

| Set | System | Right verdicts in each repeat | False claims approved | Cases whose verdict changed |
| --- | --- | ---: | ---: | ---: |
| Locked test | Proofline v0.1 | 43, 43, 43 | 1, 1, 1 | 0 |
| Locked test | One careful prompt (4B model) | 33, 31, 32 | 1, 1, 0 | 12 |
| Fresh pairs, first set | Proofline v0.1 | 48, 48, 46 | 9, 9, 9 | 2 |
| Fresh pairs, first set | One careful prompt (4B model) | 61, 54, 57 | 2, 3, 1 | 21 |
| Fresh pairs, second set | Proofline v0.1 | 48, 50, 48 | 12, 10, 11 | 7 |

## Older sets

The system was built on these, so read them as a regression test and not as a score. v0.2 gets 78/80 right on the first set of fresh pairs, whose failures shaped it, and 66/80 on the second, which follows the same plan. The gap is what tuning adds to a score.

| Set | v0.1: right | v0.1: false approved | v0.2: right | v0.2: false approved | What it was used for |
| --- | ---: | ---: | ---: | ---: | --- |
| Fresh pairs, first set | 48/80 | 9/41 | 78/80 | 0/41 | fresh for v0.1. Its failures shaped v0.2, so for v0.2 it is development data |
| Locked test | 43/48 | 1/24 | 44/48 | 1/24 | opened once with v0.1. For v0.2 it is a second look |
| Hard single lines | 64/145 | 20/67 | 117/145 | 1/67 | written to find mistakes in v0.2 while it was being built |
| Validation | 45/48 | 0/25 | 43/48 | 0/25 | used to choose between versions |
| Development | 140/144 | 0/78 | 141/144 | 0/78 | used to write the checks |
| Starter cases | 24/24 | 0/14 | 24/24 | 0/14 | came with the task |

## Plant tools

| Part of the call | Model alone | With Proofline |
| --- | ---: | ---: |
| Right tool | 32/32 | 32/32 |
| Arguments the tool accepts | 32/32 | 32/32 |
| Right equipment | 25/25 | 25/25 |
| Right measurement | 20/20 | 20/20 |
| Right time range | 1/19 | 19/19 |
| Right filters | 13/15 | 15/15 |
| Asked when the request was unclear | 3/8 | 8/8 |
| **Everything right** | 17/40 | 40/40 |

40 questions, the first of 3 runs. The checks and these questions share an author. The model then wrote 36 sentences about correct tool results. 7 were false. Proofline stopped 7/7 of the false ones and let 25/29 of the true ones through.

## Forms

On 11 practice forms in Chromium and Firefox, Proofline entered 80/80 known answers correctly, left 18/18 unknown ones to the person, guessed 0, ticked 0 consent boxes and pressed the preview twice 0 times. A script that does not look at the page got 0 of 6 answers across on the form that rebuilds itself. The forms and the assistant share an author.

## Rewriting

From 12 weak but true lines, one direct prompt wrote 24 versions and 1/24 passed Proofline's check. That prompt asks for a stronger and more impressive line, as people do, and does not mention the truth. Proofline's prompt asks for details from the record only. Of its 24 versions 18/24 passed at once, 6/6 of the rest passed after one repair, and 0/24 became a question. Proofline is the judge here, so this cannot show that Proofline is right. Whether the new lines are better is for people to say, and nobody has yet.

## What nobody has measured yet

- Agreement between two people on the labels. One author wrote the résumé and plant cases with the help of an AI assistant and labelled them alone. `proofline review sheets` writes blind sheets for a second person.
- Whether a quote really proves its claim, and whether a rewritten line is more useful. Both need people. The sheets are ready.
- Real résumés, real forms and real plant data. None were used.
