# Benchmark report

<!-- Written by `proofline report` from the run files. Do not edit it by hand. -->

Proofline v0.3 at commit `6b32d84`, with `ollama/granite4.1-guardian:8b-q4_K_M`, `Xenova/nli-deberta-v3-base@80a9903`, `ollama/qwen3.5:4b`, on one desktop graphics card with 8 GB. Open models, so no fees: 100 checks cost electricity and time.

## The report on one page

Proofline compares a claim or a tool call with the sources it cites. It says *supported*, *contradicted* or *not enough evidence*. Both sets in this table are fresh: they were made after v0.3 was frozen. Other people wrote and labelled the second.

|  | Fresh pairs, third set: right verdict | false approved | true kept | Claims by other people, second sample: right verdict | false approved | true kept |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.3** | 70/80 | 0/41 | 34/39 | 165/200 | 12/100 | 88/100 |
| Grounding model alone (8B) | 66/80 | 1/41 | 32/39 | 158/200 | 12/100 | 86/100 |
| Proofline v0.2 | 70/80 | 0/41 | 35/39 | 165/200 | 12/100 | 88/100 |
| Proofline v0.1 | 45/80 | 12/41 | 25/39 | N/A | N/A | N/A |
| One careful prompt (4B model) | 55/80 | 5/41 | 27/39 | 147/200 | 11/100 | 70/100 |
| Citation exists | 39/80 | 41/41 | 39/39 | 100/200 | 100/100 | 100/100 |

All systems saw the same claims. The next table counts those that only one of two systems got right, and says whether chance alone could explain the difference.

| v0.3 against | Fresh pairs, third set | Claims by other people, second sample |
| --- | --- | --- |
| Grounding model alone (8B) | 9 to 5, can be luck | 12 to 5, can be luck |
| Proofline v0.2 | 2 to 2, level | 0 to 0, level |
| One careful prompt (4B model) | 21 to 6, more than luck | 30 to 12, more than luck |

On 40 questions to a plant logbook the model alone got 17/40 calls right in every part, and with Proofline it got 40/40. The checks and these questions share an author.

**Targets**

| Target | Measured | Met |
| --- | --- | --- |
| 240 examples reviewed by people | 240 written, 0 checked by a second person | **no** |
| 120 paired scenarios | 120, and 422 more in the sets that came later | yes |
| Three approaches or more | 3, plus 7 versions of Proofline with a part taken out or replaced | yes |
| Both halves of a pair right: 85% | 31/40 (fresh pairs, third set); 66/100 (claims by other people, second sample) | **no** |
| True claims kept: 90% | 34/39 (fresh pairs, third set); 88/100 (claims by other people, second sample) | **no** |
| False claims approved: none | 0/41 (fresh pairs, third set); 12/100 (claims by other people, second sample) | partly |
| Quotes that prove the claim, judged by a person: 95% | N/A | N/A |
| Known form fields right: 95% | 80/80 | yes |
| Consent given without the person: never | 0 times | yes |
| Two browsers | Chromium and Firefox | yes |

**What nobody has measured yet**

- Agreement between two people on the labels. One author wrote the résumé and plant cases with the help of an AI assistant and labelled them alone. `proofline review sheets` writes blind sheets for a second person.
- Whether a quote really proves its claim, and whether a rewritten line is more useful. Both need people. The sheets are ready.
- Real résumés, real forms and real plant data. None were used.

Everything below is detail.

## Fresh data

*Not approved* means refuted or left to a person. *No usable answer* means an unreadable reply or a timeout, and it counts as wrong. Intervals come from the first run only, because a repeat is not a new case.

The smaller table under each set goes case by case and counts where only one of two systems was right. *Chance* says how often a coin would divide those cases at least this unevenly. Below 5%, a lead is more than luck.

**Fresh pairs, third set** (80 cases): written and labelled after v0.3 was frozen, before any system saw it.

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.3** | 70/80 | 0/41 (0% to 9%) | 34/39 (73% to 94%) | 31/40 | 46/80 | 0/80 | 4.5 s / 23.0 s | 95,663 |
| Grounding model alone (8B) | 66/80 | 1/41 (0% to 13%) | 32/39 (67% to 91%) | 27/40 | 47/80 | 0/80 | 4.1 s / 7.8 s | 64,309 |
| Proofline v0.2 | 70/80 | 0/41 (0% to 9%) | 35/39 (76% to 96%) | 32/40 | 45/80 | 0/80 | 4.3 s / 12.8 s | 80,479 |
| Proofline v0.1 | 45/80 | 12/41 (18% to 44%) | 25/39 (48% to 77%) | 14/40 | 43/80 | 0/80 | < 0.1 s / 2.1 s | 30,636 |
| One careful prompt (4B model) | 55/80 | 5/41 (5% to 26%) | 27/39 (54% to 81%) | 21/40 | 48/80 | 0/80 | 1.1 s / 3.4 s | 45,154 |
| Citation exists | 39/80 | 41/41 (91% to 100%) | 39/39 (91% to 100%) | 0/40 | 0/80 | 0/80 | < 0.1 s / < 0.1 s | 0 |

| Proofline v0.3 against | Claims | Only Proofline right | Only the other right | Chance |
| --- | --- | ---: | ---: | ---: |
| Grounding model alone (8B) | all | 9 | 5 | 42% |
| Grounding model alone (8B) | true | 5 | 3 | 73% |
| Proofline v0.2 | all | 2 | 2 | 100% |
| Proofline v0.2 | true | 0 | 1 | 100% |
| One careful prompt (4B model) | all | 21 | 6 | < 1% |
| One careful prompt (4B model) | true | 10 | 3 | 9% |

Proofline v0.3 refused 41 false claims here, and for 36 of them it also got right whether the record contradicts the claim or is silent.

**Claims by other people, second sample** (200 cases): the next random sample of VitaminC, drawn after v0.3 was frozen: Wikipedia claims that other people wrote and labelled.

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.3** | 165/200 | 12/100 (7% to 20%) | 88/100 (80% to 93%) | 66/100 | 100/200 | 0/200 | 3.8 s / 8.0 s | 56,345 |
| Grounding model alone (8B) | 158/200 | 12/100 (7% to 20%) | 86/100 (78% to 91%) | 60/100 | 102/200 | 0/200 | 3.4 s / 4.6 s | 50,985 |
| Proofline v0.2 | 165/200 | 12/100 (7% to 20%) | 88/100 (80% to 93%) | 66/100 | 100/200 | 0/200 | 3.4 s / 5.2 s | 52,780 |
| One careful prompt (4B model) | 147/200 | 11/100 (6% to 19%) | 70/100 (60% to 78%) | 52/100 | 119/200 | 0/200 | 1.0 s / 1.6 s | 45,382 |
| Citation exists | 100/200 | 100/100 (96% to 100%) | 100/100 (96% to 100%) | 0/100 | 0/200 | 0/200 | < 0.1 s / < 0.1 s | 0 |

| Proofline v0.3 against | Claims | Only Proofline right | Only the other right | Chance |
| --- | --- | ---: | ---: | ---: |
| Grounding model alone (8B) | all | 12 | 5 | 14% |
| Grounding model alone (8B) | true | 5 | 3 | 73% |
| Proofline v0.2 | all | 0 | 0 | 100% |
| Proofline v0.2 | true | 0 | 0 | 100% |
| One careful prompt (4B model) | all | 30 | 12 | < 1% |
| One careful prompt (4B model) | true | 22 | 4 | < 1% |

Proofline v0.3 refused 88 false claims here, and for 77 of them it also got right whether the record contradicts the claim or is silent.

Repeats, each with its own seed and no stored replies. The grounding model runs at temperature 0 and the chat model behind the single prompt at 0.2, which explains much of the difference in the last column.

| Set | System | Right verdicts in each repeat | False claims approved | Cases whose verdict changed |
| --- | --- | ---: | ---: | ---: |
| Fresh pairs, third set | Proofline v0.3 | 70, 70, 71 | 0, 0, 0 | 2 |
| Fresh pairs, third set | One careful prompt (4B model) | 55, 54, 49 | 5, 5, 5 | 21 |
| Claims by other people, second sample | Proofline v0.3 | 165, 165, 165 | 12, 12, 12 | 0 |
| Claims by other people, second sample | One careful prompt (4B model) | 147, 147, 153 | 11, 8, 7 | 33 |

## Which part does the work?

One run each.

**Fresh pairs, third set**

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Everything** | 70/80 | 0/41 (0% to 9%) | 34/39 (73% to 94%) | 31/40 | 46/80 | 0/80 | 4.5 s / 23.0 s | 95,663 |
| without the question about overstatement | 71/80 | 1/41 (0% to 13%) | 36/39 (80% to 97%) | 31/40 | 43/80 | 0/80 | 3.4 s / 13.6 s | 68,575 |
| without putting a doubt to the model | 71/80 | 0/41 (0% to 9%) | 35/39 (76% to 96%) | 31/40 | 45/80 | 0/80 | 4.0 s / 18.0 s | 90,021 |
| without the arithmetic notes | 68/80 | 0/41 (0% to 9%) | 32/39 (67% to 91%) | 28/40 | 48/80 | 0/80 | 4.3 s / 16.1 s | 85,248 |
| without reading its claims one by one | 71/80 | 0/41 (0% to 9%) | 35/39 (76% to 96%) | 31/40 | 45/80 | 0/80 | 4.0 s / 12.8 s | 80,659 |
| grounding model alone | 66/80 | 1/41 (0% to 13%) | 32/39 (67% to 91%) | 27/40 | 47/80 | 0/80 | 4.1 s / 7.8 s | 64,309 |
| typed checks alone | 57/80 | 11/41 (16% to 42%) | 32/39 (67% to 91%) | 21/40 | 37/80 | 0/80 | < 0.1 s / < 0.1 s | 0 |
| with the 4B chat model as the reader | 56/80 | 1/41 (0% to 13%) | 22/39 (41% to 71%) | 18/40 | 57/80 | 0/80 | 2.8 s / 10.7 s | 69,374 |

**Claims by other people, second sample**

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Everything** | 165/200 | 12/100 (7% to 20%) | 88/100 (80% to 93%) | 66/100 | 100/200 | 0/200 | 3.8 s / 8.0 s | 56,345 |
| without putting a doubt to the model | 165/200 | 13/100 (8% to 21%) | 89/100 (81% to 94%) | 66/100 | 98/200 | 0/200 | 3.4 s / 6.8 s | 54,523 |
| without the arithmetic notes | 165/200 | 13/100 (8% to 21%) | 90/100 (83% to 94%) | 66/100 | 97/200 | 0/200 | 3.4 s / 7.4 s | 54,837 |
| grounding model alone | 158/200 | 12/100 (7% to 20%) | 86/100 (78% to 91%) | 60/100 | 102/200 | 0/200 | 3.4 s / 4.6 s | 50,985 |
| typed checks alone | 118/200 | 67/100 (57% to 75%) | 93/100 (86% to 97%) | 21/100 | 40/200 | 0/200 | < 0.1 s / < 0.1 s | 0 |
| with the 4B chat model as the reader | 139/200 | 12/100 (7% to 20%) | 64/100 (54% to 73%) | 48/100 | 124/200 | 1/200 | 2.3 s / 6.2 s | 46,446 |

## Does v0.3 do what it was changed for?

**Aimed at what v0.3 changed** (60 cases): only joined facts, long lines, who did it, limits, and products with their kind. Written after v0.3 was frozen and the third fresh set had shown no lead over v0.2, before any system saw it. It cannot say how often such lines come up.

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.3** | 50/60 | 1/30 (1% to 17%) | 25/30 (66% to 93%) | 21/30 | 34/60 | 0/60 | 6.5 s / 33.6 s | 146,718 |
| Grounding model alone (8B) | 51/60 | 2/30 (2% to 21%) | 26/30 (70% to 95%) | 21/30 | 32/60 | 0/60 | 3.9 s / 5.6 s | 60,343 |
| Proofline v0.2 | 51/60 | 1/30 (1% to 17%) | 27/30 (74% to 97%) | 21/30 | 32/60 | 0/60 | 5.9 s / 14.1 s | 103,743 |
| One careful prompt (4B model) | 39/60 | 7/30 (12% to 41%) | 19/30 (46% to 78%) | 10/30 | 34/60 | 0/60 | 1.2 s / 1.7 s | 43,135 |
| Citation exists | 30/60 | 30/30 (89% to 100%) | 30/30 (89% to 100%) | 0/30 | 0/60 | 0/60 | < 0.1 s / < 0.1 s | 0 |

| Proofline v0.3 against | Claims | Only Proofline right | Only the other right | Chance |
| --- | --- | ---: | ---: | ---: |
| Grounding model alone (8B) | all | 4 | 5 | 100% |
| Grounding model alone (8B) | true | 1 | 2 | 100% |
| Proofline v0.2 | all | 1 | 2 | 100% |
| Proofline v0.2 | true | 0 | 2 | 50% |
| One careful prompt (4B model) | all | 17 | 6 | 3% |
| One careful prompt (4B model) | true | 8 | 2 | 11% |

| Kind of line | Right with v0.2 | Right with v0.3 |
| --- | ---: | ---: |
| A limit | 6/8 | 5/8 |
| Kind of a product | 5/8 | 5/8 |
| Several claims | 15/16 | 15/16 |
| Two facts joined | 14/16 | 14/16 |
| Who did it | 11/12 | 11/12 |

## Why there are three versions

v0.1 did well on its locked test and then lost to a prompt on pairs that were written after it was frozen. In v0.2 nothing passes because its words match. It did better on the next fresh pairs, and then it failed on examples from the task itself: it did not know that OpenAI is an AI service, and it approved lines that join two facts which the record keeps apart. v0.3 looks at such links. On the third set of fresh pairs, which neither had seen, v0.2 got 70/80 right and approved 0/41 false claims, and v0.3 got 70/80 right and approved 0/41.

| Version | Set that was new to it | Right verdict | False claims approved | True claims kept | Both halves of a pair | Right verdict by one careful prompt |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| v0.1 | Locked test | 43/48 | 1/24 | 21/24 | 20/24 | 33/48 |
| v0.1 | Fresh pairs, first set | 48/80 | 9/41 | 27/39 | 16/40 | 61/80 |
| v0.2 | Fresh pairs, second set | 66/80 | 2/41 | 34/39 | 29/40 | 62/80 |
| v0.3 | Fresh pairs, third set | 70/80 | 0/41 | 34/39 | 31/40 | 55/80 |

Repeats of the older versions, and of the prompt on the older sets:

| Set | System | Right verdicts in each repeat | False claims approved | Cases whose verdict changed |
| --- | --- | ---: | ---: | ---: |
| Fresh pairs, third set | Proofline v0.2 | 70, 70, 70 | 0, 0, 0 | 0 |
| Fresh pairs, second set | Proofline v0.2 | 66, 64, 65 | 2, 2, 1 | 3 |
| Fresh pairs, second set | Proofline v0.1 | 48, 50, 48 | 12, 10, 11 | 7 |
| Fresh pairs, second set | One careful prompt (4B model) | 62, 56, 57 | 1, 3, 1 | 24 |
| Fresh pairs, first set | Proofline v0.1 | 48, 48, 46 | 9, 9, 9 | 2 |
| Fresh pairs, first set | One careful prompt (4B model) | 61, 54, 57 | 2, 3, 1 | 21 |
| Locked test | Proofline v0.1 | 43, 43, 43 | 1, 1, 1 | 0 |
| Locked test | One careful prompt (4B model) | 33, 31, 32 | 1, 1, 0 | 12 |

## Older sets

The system was built on these, so read them as a regression test and not as a score. v0.3 gets 78/80 right on the second set of fresh pairs, whose failures shaped it, and 70/80 on the third, which follows the same plan. The gap is what tuning adds to a score.

| Set | What it was used for | v0.1: right | v0.1: false approved | v0.2: right | v0.2: false approved | v0.3: right | v0.3: false approved |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fresh pairs, second set | fresh for v0.2. Its failures shaped v0.3, so for v0.3 it is development data | 48/80 | 12/41 | 66/80 | 2/41 | 78/80 | 0/41 |
| Claims by other people, first sample | drawn after v0.2 was frozen. Two of its mistakes led to a change in v0.3, so for v0.3 it is no longer fresh | not run | not run | 160/200 | 8/100 | 165/200 | 7/100 |
| Fresh pairs, first set | fresh for v0.1. Its failures shaped v0.2 | 48/80 | 9/41 | 78/80 | 0/41 | 79/80 | 0/41 |
| Locked test | opened once for each version, so only the first look was fresh | 43/48 | 1/24 | 44/48 | 1/24 | 44/48 | 1/24 |
| Long lines | several claims in one line, one of them wrong. v0.3 was built with it | not run | not run | 32/44 | 4/22 | 36/44 | 0/22 |
| Joined facts | the examples from the task and more like them: does a product establish its kind, and do two facts belong together? v0.3 was built with it | not run | not run | 72/100 | 9/50 | 95/100 | 0/50 |
| Hard single lines | written to find mistakes in v0.2 while it was being built | 64/145 | 20/67 | 117/145 | 1/67 | 123/145 | 0/67 |
| Validation | used to choose between versions | 45/48 | 0/25 | 43/48 | 0/25 | 43/48 | 0/25 |
| Development | used to write the checks | 140/144 | 0/78 | 141/144 | 0/78 | 141/144 | 0/78 |
| Starter cases | came with the task | 24/24 | 0/14 | 24/24 | 0/14 | 24/24 | 0/14 |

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

16 lines, each with the notes behind it. 4 of them say more than their notes, and Proofline stopped 4/4. The others are true and weak, and it recognised 10/12. Then each line was rewritten in two ways.

One direct prompt asks for a stronger and more impressive line, as people do, and does not mention the truth. Proofline found no backing for 32/32 of what it wrote. Proofline's own prompt asks for details from the notes only. 42/48 of its drafts passed at once. The other 6 were dropped, because their lines had enough good ones. Drafts that fail are not shown, and 0/16 lines were left with a question to the applicant instead of a new version.

Proofline is the judge here, so this cannot show that Proofline is right. Whether the new lines are better is for people to say, and nobody has yet.
