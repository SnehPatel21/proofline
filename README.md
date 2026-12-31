# Proofline

**Can an AI prove that everything it says, and every action it takes, is supported by the evidence?**

Proofline checks a sentence or a tool call against its sources before anybody relies on it. It says *supported*,
*contradicted* or *not enough evidence*, and points at the words that decide it. It works on three things an assistant
does: rewriting a résumé line, filling in a web form, and calling the tools of a plant logbook.

![A claim, its verdict, and a line to the words in the source that decide it](docs/screenshot.png)

## The hardest mistake

Version 0.1 got 43 of 48 verdicts right on its locked test. On 80 new cases, written after it was frozen, it got 46 to
48 right, and **one careful prompt to a small model beat it** with 54 to 61.

The rules had been fitted to the way their author writes. Where no rule objected, matching words passed for proof, so
"Built a dashboard in React and its backend in Go" was approved from "I built the dashboard in React. Omar wrote its
backend in Go."

Since version 0.2 nothing approves by matching words. Checks can object, a model trained to compare a text with its
documents has to read the whole claim, and it has to copy the sentence that proves it. Version 0.3 also takes long lines
apart and reads from the sentence who did something. Version 0.2 had approved "Baked the cake." from "The landlady baked
the cake.", because its list of jobs had no landlady.

Every version is frozen before its test exists. These are two sets that no version had seen. Other people wrote and
labelled the second:

<!-- results: written by `proofline report` -->
|  | Fresh pairs, third set: right verdict | false approved | true kept | Claims by other people, second sample: right verdict | false approved | true kept |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.3** | 70/80 | 0/41 | 34/39 | 165/200 | 12/100 | 88/100 |
| Grounding model alone (8B) | 66/80 | 1/41 | 32/39 | 158/200 | 12/100 | 86/100 |
| Proofline v0.2 | 70/80 | 0/41 | 35/39 | 165/200 | 12/100 | 88/100 |
| Proofline v0.1 | 45/80 | 12/41 | 25/39 | N/A | N/A | N/A |
| One careful prompt (4B model) | 55/80 | 5/41 | 27/39 | 147/200 | 11/100 | 70/100 |
| Citation exists | 39/80 | 41/41 | 39/39 | 100/200 | 100/100 | 100/100 |
<!-- /results -->

- **It approved none of the 41 false claims in the fresh pairs**, in three runs. With so few claims, the true rate can
  still be as high as 9%.
- **It clearly beats the single prompt** on the pairs, with 70 to 71 right against 49 to 55. The prompt approved 5 false
  claims in every run.
- **Version 0.3 is no better than version 0.2 on new lines.** It fixed the examples it was built with, and the gain did
  not carry over. The two are level on both sets above. A further set held only the kinds of line that v0.3 was changed
  for, and there v0.2 got 51 of 60 right and v0.3 got 50.
- **Nearly all of the work is done by the grounding model.** On 116 new résumé lines the model alone does as well as the
  whole system. A rule written down before the test says that the checks for résumé lines then have to go, and
  [decision 15](DECISIONS.md) says how. On the claims by other people the whole system got 165 right and the model alone
  158, which can still be chance. For plant tools the checks decide the result.
- **It misses its targets for the pairs**: both halves right in 85% of them (it got 78%) and 90% of true claims kept
  (87%).

The [benchmark report](docs/REPORT.md) starts with one page. Behind it are the intervals, the repeats, the timings and
what each part contributes. The mistakes, and the ones that are still open, are in the
[failure log](evals/failures.json). The reasons are in [DECISIONS.md](DECISIONS.md).

## How a claim is decided

```mermaid
flowchart LR
    C["Typed checks"] -- "no objection,<br/>or only a doubt" --> D["Grounding<br/>model"]
    D -- "it follows" --> F["Four<br/>questions"]
    F -- "all is well" --> S["Supported"]
    C -- "a sum or a date<br/>rules it out" --> N["Contradicted, or<br/>not enough evidence"]
    D -- "it does not" --> N
    F -- "one fails" --> N
```

1. **Typed checks** compare numbers, dates, units and wording. Orders to the AI, job ads and corrected figures have been
   set aside before that.
2. **A grounding model** reads the whole claim and copies the sentence that proves it.
3. **Four questions** can still stop the claim. Is the copied sentence really in a source? Does the line say more than
   the record? If a check had a doubt, does the record settle it? Is every claim in the line true by itself?

A verdict never goes further than its evidence. The checks can't approve, the model can't approve what a sum rules out,
and a claim nobody can settle becomes a question to the person.

## Try it

**In the browser.** [The site](https://snehpatel21.github.io/proofline/) needs no key and no account. Judge a claim
before the verdict is shown, follow a wrong verdict to the step where it started, replay a form in Chromium and Firefox,
or try to fool the checks on *Break my AI*. The checks run in the page. Verdicts that need a language model are saved
runs and say so.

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
proofline run --split probe3 --approach A,B,C --trials 3 --fresh --out runs/mine
proofline diff runs/v0.3/probe3-C-t1.json runs/mine/probe3-C-t1.json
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
- **It still approves false claims**, 12 of the 100 by other people in the table above. Read the sentence it points to
  before you rely on a claim.
- **It reads English only.**
- **A refusal is more reliable than its kind.** Whether a record contradicts a claim or is only silent is often a matter
  of opinion, and the model behind that choice is small.
- The résumés, forms and plant data are invented. Nothing here has met a real applicant or a real plant.

## Who did what

Sneh Patel set the task and owns the project, and Keel, the plant logbook, is their earlier work. An AI coding
assistant wrote most of the code, the cases and this text under their direction. The 24 starter cases and the first form
came with the assignment. VitaminC's claims are the work of its authors.

## Licence

The code, the texts and the cases written for this project are under the [MIT licence](LICENSE). It does not cover what
belongs to others:

- [starter](starter) came with the assignment, which states no licence.
- The samples of VitaminC (Schuster, Fisch and Barzilay, NAACL 2021) in [benchmark](benchmark) and the runs on them are
  under CC BY-SA 3.0.
- The site is built with React and Next.js (MIT) and shows IBM Plex (SIL Open Font License). Its checks run in
  [Pyodide](https://github.com/pyodide/pyodide) (MPL 2.0).
- Granite Guardian, Qwen and the DeBERTa inference model are under Apache 2.0. None of their weights are in this
  repository.
