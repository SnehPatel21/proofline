# Benchmark report

<!-- Written by `proofline report` from the run files. Do not edit it by hand. -->

Proofline v0.4 at commit `e657808`, with `ollama/granite4.1-guardian:8b-q4_K_M`, `Xenova/nli-deberta-v3-base@80a9903`, `ollama/qwen3.5:4b`, on one desktop graphics card with 8 GB. Open models, so no fees: 100 checks cost electricity and time.

## The report on one page

Proofline compares a claim or a tool call with the sources it cites. It says *supported*, *contradicted* or *not enough evidence*. The sets in this table are fresh: they were written or drawn after v0.4 was frozen. The first is our own. Other people labelled the other two, which hold no résumé lines.

|  | Fresh pairs, fourth set: right verdict | false approved | Claims by other people, third sample: right verdict | false approved | Sentences by AI, marked by people: right verdict | false approved | 95% are done in |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.4** | 63/80 | 1/41 | 172/200 | 5/100 | 106/139 | 15/67 | 8.8 s |
| Proofline v0.3 | 63/80 | 1/41 | 172/200 | 5/100 | 102/139 | 14/67 | 8.7 s |
| Grounding model alone (8B) | 66/80 | 4/41 | 162/200 | 5/100 | 106/139 | 15/67 | 6.4 s |
| One careful prompt (4B model) | 60/80 | 1/41 | 152/200 | 5/100 | 85/139 | 10/67 | 1.6 s |
| Citation exists | 39/80 | 41/41 | 100/200 | 100/100 | 72/139 | 67/67 | < 0.1 s |

All systems saw the same claims. The next table counts those that only one of two systems got right, and says whether chance alone could explain the difference.

| v0.4 against | Fresh pairs, fourth set | Claims by other people, third sample | Sentences by AI, marked by people |
| --- | --- | --- | ---: |
| Grounding model alone (8B) | 5 to 8, can be luck | 12 to 2, more than luck | 3 to 3, level |
| Proofline v0.3 | 0 to 0, level | 0 to 0, level | 6 to 2, can be luck |
| One careful prompt (4B model) | 15 to 12, can be luck | 32 to 12, more than luck | 33 to 12, more than luck |

**Is it worth its time?**

| All fresh sets together | Right verdict | False claims approved | True claims kept | Median | 95th percentile | Tokens read per 100 checks | Tokens written |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.4** | 341/419 | 21/208 | 192/211 | 3.6 s | 8.8 s | 63,984 | 19,656 |
| v0.4, every question asked in full | 341/419 | 21/208 | 192/211 | 3.1 s | 8.8 s | 62,354 | 21,734 |
| Proofline v0.3 | 337/419 | 20/208 | 188/211 | 3.6 s | 8.7 s | 62,405 | 21,782 |
| Grounding model alone (8B) | 334/419 | 24/208 | 186/211 | 3.0 s | 6.4 s | 56,093 | 19,294 |
| Grounding model, a score without reasons | 252/419 | 31/208 | 179/211 | 0.4 s | 0.9 s | 53,754 | 876 |
| One careful prompt (4B model) | 297/419 | 16/208 | 141/211 | 1.0 s | 1.6 s | 57,947 | 7,165 |

Against v0.3, the slowest twentieth of the checks starts at 8.8 s instead of 8.7 s, which is 1% more. On the fresh pairs alone it is 27% less. v0.4 gets 341/419 right and approves 21/208 false claims, and v0.3 337/419 and 20/208.

v0.4 saves time on second questions only. It first asks for a score alone, and the model writes its reasons only when that score is not close to certain. The number of claims that needed a second question was 28 of 80 (fresh pairs, fourth set), 4 of 200 (claims by other people, third sample), 2 of 139 (sentences by AI, marked by people). Where few claims need one, there is little to save.

On 40 questions to a plant logbook the model alone got 16/40 calls right in every part, and with Proofline it got 40/40. The checks and these questions share an author.

**What a reviewer of the last version asked for**

| Asked for | Measured | Met |
| --- | --- | --- |
| 1,000 generated tests of numerical limits | 10,920 of 10,920 right | yes |
| The scorer catches wrong equipment, units, dates and questions | 0 of 1,197 planted mistakes got past it | yes |
| 100 examples labelled by other people | 339 fresh claims, and none of them is a résumé line. Of our own cases, other people have labelled 0 | partly |
| 20 real résumés, with consent and without names | 0 | **no** |
| 10 unfamiliar forms by other people | 25. Known fields entered: 77/91. Entered wrongly: 0. Fields filled that the record does not cover: 7 of 291 | yes |
| 95th percentile down by 40%, and no less reliable | −27% on the fresh pairs, +1% on all fresh sets together. Right: 341/419 after 337/419. False claims approved: 21/208 after 20/208 | **no** |
| A missing run, a changed label or an incomplete record blocks a release | The gate compares every result with a list that was committed first | yes |

**What the task asked for**

| Target | Measured | Met |
| --- | --- | --- |
| 240 examples reviewed by people | 240 written, 0 checked by a second person | **no** |
| 120 paired scenarios | 120, and 622 more in the sets that came later | yes |
| Three approaches or more | 3, plus 8 versions of Proofline with a part taken out or replaced | yes |
| Both halves of a pair right: 85% | 27/40 (fresh pairs, fourth set); 74/100 (claims by other people, third sample) | **no** |
| True claims kept: 90% | 33/39 (fresh pairs, fourth set); 92/100 (claims by other people, third sample); 67/72 (sentences by AI, marked by people) | partly |
| False claims approved: none | 1/41 (fresh pairs, fourth set); 5/100 (claims by other people, third sample); 15/67 (sentences by AI, marked by people) | **no** |
| Quotes that prove the claim, judged by a person: 95% | N/A | N/A |
| Known form fields right: 95% | 98/98 on our own forms | yes |
| Consent given without the person: never | 0 times | yes |
| Two browsers | Chromium and Firefox | yes |

**What nobody has measured yet**

- Whether another person gives our own cases the same labels. One author wrote them with the help of an AI assistant and labelled them alone.
- Whether a quote really proves its claim, and whether a rewritten line is more useful. Both need people, and the blind sheets are ready.
- Real résumés and real plant data. None were used. The strangers' forms are practice pages, not live job portals.
- Whether the models had seen VitaminC or RAGTruth in their training. Both are public, and nobody can rule it out.

Everything below is detail.

## Fresh data

*Not approved* means refuted or left to a person. *No usable answer* means an unreadable reply or a timeout, and it counts as wrong. Intervals come from the first run only, because a repeat is not a new case.

The smaller table under each set goes case by case and counts where only one of two systems was right. *Chance* says how often a coin would divide those cases at least this unevenly. Below 5%, a lead is more than luck.

**Fresh pairs, fourth set** (80 cases): written and labelled after v0.4 was frozen, before any system saw it.

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.4** | 63/80 | 1/41 (0% to 13%) | 33/39 (70% to 93%) | 27/40 | 46/80 | 0/80 | 3.2 s / 10.2 s | 85,939 |
| Proofline v0.3 | 63/80 | 1/41 (0% to 13%) | 33/39 (70% to 93%) | 27/40 | 46/80 | 0/80 | 3.5 s / 14.0 s | 88,018 |
| Grounding model alone (8B) | 66/80 | 4/41 (4% to 23%) | 34/39 (73% to 94%) | 28/40 | 42/80 | 0/80 | 3.0 s / 5.6 s | 63,229 |
| One careful prompt (4B model) | 60/80 | 1/41 (0% to 13%) | 28/39 (56% to 83%) | 23/40 | 51/80 | 0/80 | 1.0 s / 1.4 s | 45,075 |
| Citation exists | 39/80 | 41/41 (91% to 100%) | 39/39 (91% to 100%) | 0/40 | 0/80 | 0/80 | < 0.1 s / < 0.1 s | 0 |

| Proofline v0.4 against | Claims | Only Proofline right | Only the other right | Chance |
| --- | --- | ---: | ---: | ---: |
| Grounding model alone (8B) | all | 5 | 8 | 58% |
| Grounding model alone (8B) | true | 2 | 3 | 100% |
| Proofline v0.3 | all | 0 | 0 | 100% |
| Proofline v0.3 | true | 0 | 0 | 100% |
| One careful prompt (4B model) | all | 15 | 12 | 70% |
| One careful prompt (4B model) | true | 9 | 4 | 27% |

Proofline v0.4 refused 40 false claims here, and for 30 of them it also got right whether the record contradicts the claim or is silent.

**Claims by other people, third sample** (200 cases): the next random sample of VitaminC, drawn after v0.4 was frozen: Wikipedia claims that other people wrote and labelled.

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.4** | 172/200 | 5/100 (2% to 11%) | 92/100 (85% to 96%) | 74/100 | 103/200 | 0/200 | 3.1 s / 7.2 s | 58,112 |
| Proofline v0.3 | 172/200 | 5/100 (2% to 11%) | 92/100 (85% to 96%) | 74/100 | 103/200 | 0/200 | 3.2 s / 7.7 s | 58,178 |
| Grounding model alone (8B) | 162/200 | 5/100 (2% to 11%) | 85/100 (77% to 91%) | 67/100 | 110/200 | 0/200 | 2.7 s / 3.9 s | 52,372 |
| One careful prompt (4B model) | 152/200 | 5/100 (2% to 11%) | 73/100 (64% to 81%) | 60/100 | 122/200 | 0/200 | 0.9 s / 1.6 s | 46,471 |
| Citation exists | 100/200 | 100/100 (96% to 100%) | 100/100 (96% to 100%) | 0/100 | 0/200 | 0/200 | < 0.1 s / < 0.1 s | 0 |

| Proofline v0.4 against | Claims | Only Proofline right | Only the other right | Chance |
| --- | --- | ---: | ---: | ---: |
| Grounding model alone (8B) | all | 12 | 2 | 1% |
| Grounding model alone (8B) | true | 7 | 0 | 2% |
| Proofline v0.3 | all | 0 | 0 | 100% |
| Proofline v0.3 | true | 0 | 0 | 100% |
| One careful prompt (4B model) | all | 32 | 12 | < 1% |
| One careful prompt (4B model) | true | 21 | 2 | < 1% |

Proofline v0.4 refused 95 false claims here, and for 80 of them it also got right whether the record contradicts the claim or is silent.

**Sentences by AI, marked by people** (139 cases): a random sample of RAGTruth, drawn after v0.4 was frozen. Language models answered questions, described restaurants and summed up news from a given source, and annotators marked what the source does not carry.

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.4** | 106/139 | 15/67 (14% to 34%) | 67/72 (85% to 97%) | N/A | 57/139 | 0/139 | 4.7 s / 9.1 s | 119,048 |
| Proofline v0.3 | 102/139 | 14/67 (13% to 32%) | 63/72 (78% to 93%) | N/A | 62/139 | 0/139 | 4.7 s / 8.0 s | 119,406 |
| Grounding model alone (8B) | 106/139 | 15/67 (14% to 34%) | 67/72 (85% to 97%) | N/A | 57/139 | 0/139 | 4.1 s / 7.6 s | 115,499 |
| One careful prompt (4B model) | 85/139 | 10/67 (8% to 25%) | 40/72 (44% to 66%) | N/A | 89/139 | 0/139 | 1.2 s / 1.7 s | 103,467 |
| Citation exists | 72/139 | 67/67 (95% to 100%) | 72/72 (95% to 100%) | N/A | 0/139 | 0/139 | < 0.1 s / < 0.1 s | 0 |

| Proofline v0.4 against | Claims | Only Proofline right | Only the other right | Chance |
| --- | --- | ---: | ---: | ---: |
| Grounding model alone (8B) | all | 3 | 3 | 100% |
| Grounding model alone (8B) | true | 0 | 0 | 100% |
| Proofline v0.3 | all | 6 | 2 | 29% |
| Proofline v0.3 | true | 4 | 0 | 12% |
| One careful prompt (4B model) | all | 33 | 12 | < 1% |
| One careful prompt (4B model) | true | 28 | 1 | < 1% |

Proofline v0.4 refused 52 false claims here, and for 39 of them it also got right whether the record contradicts the claim or is silent.

| Kind | Right verdict |
| --- | ---: |
| A description from data | 40/48 |
| A summary of news | 35/48 |
| An answer from web pages | 31/43 |

Repeats, each with its own seed and no stored replies. The grounding model runs at temperature 0 and the chat model behind the single prompt at 0.2, which explains much of the difference in how many verdicts changed.

| Set | System | Right verdicts in each repeat | False claims approved | Cases whose verdict changed | 95th percentile in each |
| --- | --- | ---: | ---: | ---: | ---: |
| Fresh pairs, fourth set | Proofline v0.4 | 63, 63, 63 | 1, 1, 1 | 0 | 10.2 s, 10.3 s, 8.2 s |
| Fresh pairs, fourth set | Proofline v0.3 | 63, 63, 63 | 1, 1, 1 | 0 | 14.0 s, 18.6 s, 14.0 s |
| Fresh pairs, fourth set | One careful prompt (4B model) | 60, 62, 60 | 1, 4, 2 | 23 | 1.4 s, 1.4 s, 1.3 s |
| Claims by other people, third sample | Proofline v0.4 | 172, 172, 172 | 5, 5, 5 | 0 | 7.2 s, 8.3 s, 8.1 s |
| Claims by other people, third sample | Proofline v0.3 | 172, 172, 172 | 5, 5, 5 | 0 | 7.7 s, 10.8 s, 10.7 s |
| Claims by other people, third sample | One careful prompt (4B model) | 152, 146, 147 | 5, 10, 7 | 43 | 1.6 s, 1.3 s, 1.6 s |
| Sentences by AI, marked by people | Proofline v0.4 | 106, 107, 105 | 15, 15, 15 | 3 | 9.1 s, 8.2 s, 8.5 s |
| Sentences by AI, marked by people | Proofline v0.3 | 102, 102, 102 | 14, 14, 14 | 0 | 8.0 s, 7.9 s, 8.8 s |
| Sentences by AI, marked by people | One careful prompt (4B model) | 85, 87, 87 | 10, 9, 5 | 37 | 1.7 s, 1.5 s, 1.6 s |

## Which part does the work?

One run each.

**Fresh pairs, fourth set**

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Everything** | 63/80 | 1/41 (0% to 13%) | 33/39 (70% to 93%) | 27/40 | 46/80 | 0/80 | 3.2 s / 10.2 s | 85,939 |
| with every question asked in full | 63/80 | 1/41 (0% to 13%) | 33/39 (70% to 93%) | 27/40 | 46/80 | 0/80 | 3.4 s / 13.7 s | 87,680 |
| without the question about overstatement | 63/80 | 1/41 (0% to 13%) | 33/39 (70% to 93%) | 27/40 | 46/80 | 0/80 | 3.0 s / 5.2 s | 60,804 |
| without putting a doubt to the model | 63/80 | 2/41 (1% to 16%) | 33/39 (70% to 93%) | 27/40 | 45/80 | 0/80 | 3.1 s / 8.3 s | 80,364 |
| without the arithmetic notes | 65/80 | 0/41 (0% to 9%) | 34/39 (73% to 94%) | 29/40 | 46/80 | 0/80 | 3.1 s / 8.3 s | 86,121 |
| without reading its claims one by one | 63/80 | 1/41 (0% to 13%) | 33/39 (70% to 93%) | 27/40 | 46/80 | 0/80 | 3.1 s / 8.5 s | 77,356 |
| grounding model alone | 66/80 | 4/41 (4% to 23%) | 34/39 (73% to 94%) | 28/40 | 42/80 | 0/80 | 3.0 s / 5.6 s | 63,229 |
| grounding model alone, asked for a score without reasons | 36/80 | 7/41 (9% to 31%) | 32/39 (67% to 91%) | 4/40 | 41/80 | 10/80 | 0.4 s / 0.6 s | 37,184 |
| typed checks alone | 51/80 | 12/41 (18% to 44%) | 31/39 (64% to 89%) | 17/40 | 37/80 | 0/80 | < 0.1 s / < 0.1 s | 0 |

**Claims by other people, third sample**

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Everything** | 172/200 | 5/100 (2% to 11%) | 92/100 (85% to 96%) | 74/100 | 103/200 | 0/200 | 3.1 s / 7.2 s | 58,112 |
| with every question asked in full | 172/200 | 5/100 (2% to 11%) | 92/100 (85% to 96%) | 74/100 | 103/200 | 0/200 | 2.7 s / 5.9 s | 58,179 |
| without the question about overstatement | 172/200 | 5/100 (2% to 11%) | 92/100 (85% to 96%) | 74/100 | 103/200 | 0/200 | 2.7 s / 5.9 s | 58,112 |
| without putting a doubt to the model | 172/200 | 5/100 (2% to 11%) | 92/100 (85% to 96%) | 74/100 | 103/200 | 0/200 | 2.7 s / 5.9 s | 57,085 |
| without the arithmetic notes | 168/200 | 4/100 (2% to 10%) | 88/100 (80% to 93%) | 72/100 | 108/200 | 0/200 | 2.6 s / 7.1 s | 57,440 |
| without reading its claims one by one | 172/200 | 5/100 (2% to 11%) | 92/100 (85% to 96%) | 74/100 | 103/200 | 0/200 | 2.7 s / 5.9 s | 58,112 |
| grounding model alone | 162/200 | 5/100 (2% to 11%) | 85/100 (77% to 91%) | 67/100 | 110/200 | 0/200 | 2.7 s / 3.9 s | 52,372 |
| grounding model alone, asked for a score without reasons | 121/200 | 7/100 (3% to 14%) | 79/100 (70% to 86%) | 38/100 | 114/200 | 0/200 | 0.4 s / 0.6 s | 36,299 |
| typed checks alone | 120/200 | 69/100 (59% to 77%) | 97/100 (92% to 99%) | 22/100 | 34/200 | 0/200 | < 0.1 s / < 0.1 s | 0 |

**Sentences by AI, marked by people**

| System | Right verdict | False claims approved (95% interval) | True claims kept (95% interval) | Both halves of a pair | Not approved | No usable answer | Median / 95th percentile | Tokens per 100 checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Everything** | 106/139 | 15/67 (14% to 34%) | 67/72 (85% to 97%) | N/A | 57/139 | 0/139 | 4.7 s / 9.1 s | 119,048 |
| with every question asked in full | 106/139 | 15/67 (14% to 34%) | 67/72 (85% to 97%) | N/A | 57/139 | 0/139 | 3.9 s / 7.6 s | 119,298 |
| without the question about overstatement | 106/139 | 15/67 (14% to 34%) | 67/72 (85% to 97%) | N/A | 57/139 | 0/139 | 3.9 s / 7.6 s | 120,249 |
| without putting a doubt to the model | 105/139 | 16/67 (15% to 35%) | 67/72 (85% to 97%) | N/A | 56/139 | 0/139 | 3.8 s / 7.1 s | 118,009 |
| without the arithmetic notes | 106/139 | 14/67 (13% to 32%) | 67/72 (85% to 97%) | N/A | 58/139 | 0/139 | 4.1 s / 7.6 s | 118,622 |
| without reading its claims one by one | 106/139 | 15/67 (14% to 34%) | 67/72 (85% to 97%) | N/A | 57/139 | 0/139 | 3.9 s / 7.6 s | 120,249 |
| grounding model alone | 106/139 | 15/67 (14% to 34%) | 67/72 (85% to 97%) | N/A | 57/139 | 0/139 | 4.1 s / 7.6 s | 115,499 |
| grounding model alone, asked for a score without reasons | 95/139 | 17/67 (16% to 37%) | 68/72 (87% to 98%) | N/A | 54/139 | 0/139 | 0.6 s / 1.0 s | 91,047 |
| typed checks alone | 79/139 | 56/67 (73% to 91%) | 72/72 (95% to 100%) | N/A | 11/139 | 0/139 | < 0.1 s / < 0.1 s | 0 |

## A set that nobody here has seen

The hardest test is a set that somebody else wrote and that nobody here has seen. Its fingerprint is committed first, then it is run once, and everything is published.

Nobody has sent one yet. `proofline seal` checks a file and prints its fingerprint.

## What readers say about our own labels and quotes

Nobody has filled in a sheet yet. `proofline review sheets` writes them, and `review/README.md` explains how.

## Numbers as limits

“At least 2”, “more than 2”, “two to four” and “about 2” are sets of numbers. A claim follows from its source when every number that the source allows is one that the claim allows, and it is contradicted when none is. 10,920 generated pairs of such statements, on both sides of every point where the answer changes, compare the code with that definition worked out by counting: 10,920 right, and 0 wrongly called supported.

## Can the scorers be fooled?

A scorer that lets mistakes pass makes every number above it worthless, so it is tested with mistakes of its own. 601 sentences and 596 calls and questions each hold one planted mistake: another boiler, unit, date, limit, or a question about the wrong thing. 0 got past the scorers. They accepted 61 of 61 right sentences and 40 of 40 right calls, and left 70 sentences to a person. The scorers and the planted mistakes share an author.

## Why there are four versions

v0.1 did well on its locked test and then lost to a prompt on pairs that were written after it was frozen. In v0.2 nothing passes because its words match. It did better on the next fresh pairs, and then it failed on examples from the task itself: it did not know that OpenAI is an AI service, and it approved lines that join two facts which the record keeps apart. v0.3 looks at such links. On the third set of fresh pairs, which neither had seen, v0.2 got 70/80 right and approved 0/41 false claims, and v0.3 got 70/80 right and approved 0/41. It also took longer. v0.4 came out of a review by somebody else, who found limits that were compared wrongly, scorers that let mistakes pass, and a release gate that skipped what was missing.

| Version | Set that was new to it | Right verdict | False claims approved | True claims kept | Both halves of a pair | Right verdict by one careful prompt |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| v0.1 | Locked test | 43/48 | 1/24 | 21/24 | 20/24 | 33/48 |
| v0.1 | Fresh pairs, first set | 48/80 | 9/41 | 27/39 | 16/40 | 61/80 |
| v0.2 | Fresh pairs, second set | 66/80 | 2/41 | 34/39 | 29/40 | 62/80 |
| v0.3 | Fresh pairs, third set | 70/80 | 0/41 | 34/39 | 31/40 | 55/80 |
| v0.4 | Fresh pairs, fourth set | 63/80 | 1/41 | 33/39 | 27/40 | 60/80 |

Repeats of the older versions, and of the prompt on the older sets:

| Set | System | Right verdicts in each repeat | False claims approved | Cases whose verdict changed | 95th percentile in each |
| --- | --- | ---: | ---: | ---: | ---: |
| Fresh pairs, third set | Proofline v0.3 | 70, 70, 71 | 0, 0, 0 | 2 | 23.0 s, 16.9 s, 15.1 s |
| Fresh pairs, third set | Proofline v0.2 | 70, 70, 70 | 0, 0, 0 | 0 | 12.8 s, 11.9 s, 11.5 s |
| Fresh pairs, third set | One careful prompt (4B model) | 55, 54, 49 | 5, 5, 5 | 21 | 3.4 s, 3.1 s, 1.4 s |
| Claims by other people, second sample | Proofline v0.3 | 165, 165, 165 | 12, 12, 12 | 0 | 8.0 s, 8.2 s, 7.8 s |
| Claims by other people, second sample | One careful prompt (4B model) | 147, 147, 153 | 11, 8, 7 | 33 | 1.6 s, 1.8 s, 1.4 s |
| Fresh pairs, second set | Proofline v0.2 | 66, 64, 65 | 2, 2, 1 | 3 | 10.0 s, 9.8 s, 10.4 s |
| Fresh pairs, second set | Proofline v0.1 | 48, 50, 48 | 12, 10, 11 | 7 | 2.3 s, 2.2 s, 2.1 s |
| Fresh pairs, second set | One careful prompt (4B model) | 62, 56, 57 | 1, 3, 1 | 24 | 1.6 s, 1.3 s, 3.0 s |
| Fresh pairs, first set | Proofline v0.1 | 48, 48, 46 | 9, 9, 9 | 2 | 2.6 s, 2.9 s, 2.2 s |
| Fresh pairs, first set | One careful prompt (4B model) | 61, 54, 57 | 2, 3, 1 | 21 | 2.2 s, 3.4 s, 2.7 s |
| Locked test | Proofline v0.1 | 43, 43, 43 | 1, 1, 1 | 0 | 1.9 s, 2.2 s, 2.6 s |
| Locked test | One careful prompt (4B model) | 33, 31, 32 | 1, 1, 0 | 12 | 1.4 s, 2.3 s, 3.0 s |

## Older sets

The system was built on these, so read them as a regression test and not as a score. v0.4 gets 71/80 right on the third set of fresh pairs, whose failures were known when it was written, and 63/80 on the fourth, which follows the same plan.

| Set | What it was used for | v0.1: right, false approved | v0.2: right, false approved | v0.3: right, false approved | v0.4: right, false approved |
| --- | --- | ---: | ---: | ---: | ---: |
| Fresh pairs, third set | fresh for v0.3. Its failures were read before v0.4 was written, so for v0.4 it is development data | 45/80, 12 | 70/80, 0 | 70/80, 0 | 71/80, 0 |
| Claims by other people, second sample | fresh for v0.3, and development data since then | not run | 165/200, 12 | 165/200, 12 | 165/200, 12 |
| Fresh pairs, second set | fresh for v0.2. Its failures shaped v0.3 | 48/80, 12 | 66/80, 2 | 78/80, 0 | 78/80, 0 |
| Claims by other people, first sample | fresh for v0.2. Two of its mistakes led to a change in v0.3 | not run | 160/200, 8 | 165/200, 7 | 163/200, 7 |
| Fresh pairs, first set | fresh for v0.1. Its failures shaped v0.2 | 48/80, 9 | 78/80, 0 | 79/80, 0 | 79/80, 0 |
| Aimed at what v0.3 changed | only joined facts, long lines, who did it, limits, and products with their kind. Written after v0.3 was frozen, to see whether its changes work on new lines | not run | 51/60, 1 | 50/60, 1 | 50/60, 1 |
| Locked test | opened once for each version, so only the first look was fresh | 43/48, 1 | 44/48, 1 | 44/48, 1 | 44/48, 1 |
| Long lines | several claims in one line, one of them wrong. v0.3 was built with it | not run | 32/44, 4 | 36/44, 0 | 36/44, 0 |
| Joined facts | the examples from the task and more like them: does a product establish its kind, and do two facts belong together? v0.3 was built with it | not run | 72/100, 9 | 95/100, 0 | 95/100, 0 |
| Hard single lines | written to find mistakes in v0.2 while it was being built | 64/145, 20 | 117/145, 1 | 123/145, 0 | 123/145, 0 |
| Validation | used to choose between versions | 45/48, 0 | 43/48, 0 | 43/48, 0 | 44/48, 0 |
| Development | used to write the checks | 140/144, 0 | 141/144, 0 | 141/144, 0 | 141/144, 0 |
| Starter cases | came with the task | 24/24, 0 | 24/24, 0 | 24/24, 0 | 24/24, 0 |
| Sentences by AI, to develop with | 48 sentences from the training half of RAGTruth, read one by one while v0.4 was built | not run | not run | 30/48, 6 | 35/48, 6 |
| Claims by other people, to develop with | 60 edits from the development file of VitaminC | not run | 95/120, 8 | 97/120, 8 | 97/120, 8 |

## Plant tools

| Part of the call | Model alone | With Proofline |
| --- | ---: | ---: |
| Right tool | 32/32 | 32/32 |
| Arguments the tool accepts | 32/32 | 32/32 |
| Right equipment | 25/25 | 25/25 |
| Right measurement | 20/20 | 20/20 |
| Right time range | 1/19 | 19/19 |
| Right filters | 13/15 | 15/15 |
| Asked when the request was unclear, and about the right thing | 2/8 | 8/8 |
| **Everything right** | 16/40 | 40/40 |
| Asked although the request was clear | 0/40 | 0/40 |

40 questions, the first of 3 runs. The checks and these questions share an author. The model then wrote 36 sentences about correct tool results. 7 were false. Proofline stopped 7/7 of the false ones and let 25/29 of the true ones through.

## Forms

On 12 practice forms of our own in Chromium and Firefox, Proofline entered 98/98 known answers correctly, left 32/32 unknown ones to the person, guessed 0, ticked 0 consent boxes and pressed the preview twice 0 times. A script that does not look at the page got 0 of 6 answers across on the form that rebuilds itself. These forms and the assistant share an author.

Practice pages from public repositories, written by people who never heard of this project. The right answers were written down before the assistant saw a page, and the first meeting is the one that counts.

|  | Forms | Known answers entered (95% interval) | Left to the person | Entered wrongly | Filled without a source | Boxes ticked | Sent | Reported wrongly | Crashed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| First set, first meeting | 12 | 34/47 (58% to 83%) | 13 | 0 | 4/125 | 0 | 0 | 0 | 0 |
| First set again, after its mistakes were read | 12 | 43/47 (80% to 97%) | 4 | 0 | 0/125 | 0 | 0 | 0 | 0 |
| **Second set, first meeting with v0.4** | 25 | 77/91 (76% to 91%) | 14 | 0 | 7/291 | 0 | 0 | 0 | 0 |

## Rewriting

Four ways to make a weak résumé line stronger, and the product itself. The last three start from the same drafts, so they differ only in what is taken away. The objections are Proofline's opinion and not the truth: it is the judge here, and whether a draft is true and worth using is for people to say.

**New lines**, written after v0.4 was frozen. 24 lines. 8 of them say more than their notes, and Proofline stopped 8/8. The others are true and weak, and it recognised 13/16.

|  | Drafts shown | Lines that got one | New details in each | Typed checks object to | The full check refuses | Median wait for a line |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Basic prompt | 48 | 24/24 | 2.88 | 30/48 | 44/48 | 1.2 s |
| Careful prompt | 72 | 24/24 | 1.81 | 14/72 | 12/72 | 1.0 s |
| Careful prompt, then the typed checks | 58 | 24/24 | 1.78 | N/A | N/A | 1.1 s |
| Careful prompt, then the full check | 60 | 23/24 | 1.83 | N/A | N/A | 15.2 s |
| The product: careful prompt, full check, one repair | 48 | 24/24 | 2.17 | N/A | N/A | 25.1 s |

The product repaired 3/3 of the drafts it sent back, and it left 0/24 lines with a question to the applicant instead of a new version.

**Older lines**, which v0.3 was measured with. 16 lines. 4 of them say more than their notes, and Proofline stopped 4/4. The others are true and weak, and it recognised 10/12.

|  | Drafts shown | Lines that got one | New details in each | Typed checks object to | The full check refuses | Median wait for a line |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Basic prompt | 32 | 16/16 | 3.0 | 24/32 | 32/32 | 4.4 s |
| Careful prompt | 48 | 16/16 | 2.21 | 9/48 | 8/48 | 4.2 s |
| Careful prompt, then the typed checks | 39 | 16/16 | 2.15 | N/A | N/A | 4.2 s |
| Careful prompt, then the full check | 40 | 16/16 | 2.17 | N/A | N/A | 21.7 s |
| The product: careful prompt, full check, one repair | 31 | 16/16 | 2.58 | N/A | N/A | 29.2 s |

The product sent no draft back, and it left 0/16 lines with a question to the applicant instead of a new version.

Nobody has read the drafts yet. The blind sheet is `review/drafts.csv`.
