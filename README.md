# Proofline

**Can an AI prove that everything it says, and every action it takes, is supported by the evidence?**

Proofline checks a sentence or a tool call against its sources before anybody relies on it. It says *supported*,
*contradicted* or *not enough evidence*, and points at the words that decide it. It works on three things an assistant
does: rewriting a résumé line, filling in a web form, and calling the tools of a plant logbook.

![A claim, its verdict, and a line to the words in the source that decide it](docs/screenshot.png)

## The hardest mistake

Version 0.1 got 43 of 48 verdicts right on its locked test. On 80 new cases, written after it was frozen, it got 46 to 48
right, and **one careful prompt to a small model beat it** with 54 to 61.

The rules had been fitted to the way their author writes. Where no rule objected, matching words passed for proof, so
"Built a dashboard in React and its backend in Go" was approved from "I built the dashboard in React. Omar wrote its
backend in Go."

In version 0.2 nothing approves by matching words. Checks can object, a model trained to compare a text with its
documents has to read the whole claim, and it has to copy the sentence that proves it. After it was frozen, it met two
sets that no version had seen. Other people wrote and labelled the second:

<!-- results: written by `proofline report` -->
|  | Fresh pairs, second set: right verdict | false approved | true kept | Claims by other people: right verdict | false approved | true kept |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.2** | 66/80 | 2/41 | 34/39 | 160/200 | 8/100 | 84/100 |
| Grounding model alone (8B) | 62/80 | 5/41 | 30/39 | 163/200 | 7/100 | 85/100 |
| Proofline v0.1 | 48/80 | 12/41 | 27/39 | N/A | N/A | N/A |
| One careful prompt (4B model) | 62/80 | 1/41 | 27/39 | 147/200 | 10/100 | 71/100 |
| Citation exists | 39/80 | 41/41 | 39/39 | 100/200 | 100/100 | 100/100 |
<!-- /results -->

N/A: version 0.1 knew only résumé lines and plant tools.

- **Version 0.2 approved 2 false claims where version 0.1 approved 12**, on the same cases.
- **It keeps more true claims than the single prompt.** On the larger set that is more than luck. Its lead in right
  verdicts may still be luck.
- **Most of the gain comes from the grounding model, and little from the checks around it.** On claims by other people
  the model does as well alone. On the pairs there were 2 false approvals with the checks and extra questions and 5
  without, and 80 cases are too few to be sure of that.
- **It misses its own targets**: both halves right in 85% of the pairs, 90% of true claims kept, and no false approval.

The [benchmark report](docs/REPORT.md) has the intervals, the repeats, the timings and what each part contributes. The
mistakes, and the ones that are still open, are in the [failure log](evals/failures.json). The reasons are in
[DECISIONS.md](DECISIONS.md).

## How a claim is decided

```mermaid
flowchart TD
    A["Claim and sources.<br/>Orders to the AI, job ads and corrected figures are set aside"] --> C["Typed checks: numbers, dates, units, wording"]
    C -- "a sum or a date rules it out" --> R["Contradicted"]
    C -- "no objection, or only a doubt" --> D["A grounding model reads the whole claim"]
    D -- "it follows" --> E["Is the sentence it copied really in a source?"]
    E -- "yes" --> F["Does the line say more than the record?"]
    F -- "no" --> G["If a check had a doubt, does the record settle it?"]
    G -- "yes, or nobody had one" --> S["Supported"]
    D -- "it does not follow" --> N["Contradicted, or not enough evidence"]
    E -- "no" --> N
    F -- "yes" --> N
    G -- "no" --> N
```

A verdict never goes further than its evidence. The checks can't approve, the model can't approve what a sum rules out,
and a claim nobody can settle becomes a question to the person.

## Try it

**In the browser.** The site needs no key and no account. Judge a claim before the verdict is shown, follow a wrong
verdict to the step where it started, replay a form in Chromium and Firefox, or try to fool the checks on *Break my AI*.
The checks run in the page. Verdicts that need a language model are saved runs and say so.

**On your computer.** Python 3.11 or newer. The checks need nothing else:

```sh
pip install -e .
proofline check "Cut load time by 60%." --evidence "Cut load time from 5 seconds to 3 seconds."
```

Approvals need the models. They are free, run in [Ollama](https://ollama.com) and fit on a graphics card with 8 GB:

```sh
ollama pull granite4.1-guardian:8b-q4_K_M && ollama pull qwen3.5:4b
pip install -e ".[server,forms,pdf,models]"
proofline check "Cut load time by 40%." --evidence "Cut load time from 5 seconds to 3 seconds." --judge
(cd web && npm ci && NEXT_PUBLIC_API=same-origin npm run build)
proofline serve        # the site and the API on http://127.0.0.1:8000, the API described at /docs
```

Or with Docker, where the models stay in Ollama on your computer: the two commands are at the top of the
[Dockerfile](Dockerfile).

**Repeat the measurements.** `--fresh` ignores stored answers, and `--max-calls` is a spending limit.

```sh
proofline run --split probe2 --approach A,B,C --trials 3 --fresh --out runs/mine
proofline diff runs/v0.2/probe2-C-t1.json runs/mine/probe2-C-t1.json
proofline report && proofline gate
```

## What is where

| Folder | Holds |
| --- | --- |
| [src/proofline](src/proofline) | `engine.py` makes the decision. `domains/` has the checks for résumés, plant tools and numbers. `forms/` fills in web forms |
| [benchmark](benchmark) | the cases, their labels, and who wrote them |
| [runs](runs) | every published result, with raw model answers, prompt versions and commit |
| [evals](evals) | the plant questions, the starting points of *Break my AI*, and the failure log |
| [web](web) | the site (Next.js) |
| [tests](tests) | pytest, browser tests, and xUnit tests against Keel's own C# |

## What it does not do

- **It cannot find out whether the notes are true.** It compares a claim with the evidence it is given.
- **The labels have one author.** An AI assistant drafted the cases and labelled them, and no second person has checked
  them. Blind sheets for that are in [review](review). Only the VitaminC claims were labelled by other people.
- **It still approves false claims**, 2 of 41 and 8 of 100 in the table above. Read the sentence it points to before you
  rely on a claim.
- **A refusal is more reliable than its kind.** Whether a record contradicts a claim or is only silent is often a matter
  of opinion, and the model behind that choice is small.
- The résumés, forms and plant data are invented. Nothing here has met a real applicant or a real plant.

## Who did what

Sneh Patel set the task and owns the project, and Keel, the plant logbook, is their earlier work. An AI coding
assistant wrote most of the code, the cases and this text under their direction. The 24 starter cases and the first form
came with the assignment. VitaminC's claims are the work of its authors.

## Licences of what it builds on

VitaminC (Schuster, Fisch and Barzilay, NAACL 2021) and the samples in this repository: CC BY-SA 3.0, see
[benchmark](benchmark). Granite Guardian, Qwen and the DeBERTa inference model: Apache 2.0, and none of their weights are in
this repository. IBM Plex: SIL Open Font License.
