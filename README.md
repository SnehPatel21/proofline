# Proofline

**Can an AI prove that everything it says, and every action it takes, is supported by the evidence?**

Proofline checks a sentence or a tool call against its sources before anybody relies on it. It says *supported*,
*contradicted* or *not enough evidence*, and points at the words that decide it. It works on three things an assistant
does: rewriting a résumé line, filling in a web form, and calling the tools of a plant logbook.

![The first page of the site: a question about the north boiler, a tool call that read the south boiler, and the two checks that caught it](docs/screenshot.png)

## The hardest mistake

Version 0.3 approved none of the 41 false claims in its fresh test. Then a reviewer read the code and broke it with one
line. The record said "at least 40 support tickets per week", the claim said "exactly 30", and the number check answered
*Number checks out*.

It got worse. The scorers gave full marks to a sentence with the right number and the wrong boiler, and the release gate
skipped a run that was missing. No test had shown any of this, because the tests and the code have the same author.

So version 0.4 is mostly about the tests:

- **A limit is a set of values.** 10,920 generated pairs of limits come out right. Version 0.3 got 9,232 of them.
- **The scorers are tested too.** 1,197 mistakes were planted in right answers. The old scorers let 404 pass, the new
  ones none.
- **A release is held to a list that is written first.** What is missing, changed or incomplete blocks it.

It was the second lesson of this kind. Version 0.1 got 43 of 48 verdicts right on its locked test, and on new cases one
careful prompt to a small model beat it. Since then every version is frozen before its test exists.

## How well does it work?

None of these claims existed here before version 0.4 was frozen. The first set is our own. Other people wrote or marked
the other two: claims about Wikipedia, and sentences by language models.

<!-- results: written by `proofline report` -->
|  | Fresh pairs, fourth set: right verdict | false approved | Claims by other people, third sample: right verdict | false approved | Sentences by AI, marked by people: right verdict | false approved | 95% are done in |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Proofline v0.4** | 63/80 | 1/41 | 172/200 | 5/100 | 106/139 | 15/67 | 8.8 s |
| Proofline v0.3 | 63/80 | 1/41 | 172/200 | 5/100 | 102/139 | 14/67 | 8.7 s |
| Grounding model alone (8B) | 66/80 | 4/41 | 162/200 | 5/100 | 106/139 | 15/67 | 6.4 s |
| One careful prompt (4B model) | 60/80 | 1/41 | 152/200 | 5/100 | 85/139 | 10/67 | 1.6 s |
| Citation exists | 39/80 | 41/41 | 100/200 | 100/100 | 72/139 | 67/67 | < 0.1 s |
<!-- /results -->

- **Version 0.4 reads no better than version 0.3.** On the first two sets the two give the same verdict every time. On
  the sentences by AI it got 106 right instead of 102, which can be luck.
- **It still approves false claims**: 1 of 41, 5 of 100 and 15 of 67. More than one in five false sentences by language
  models got past it.
- **One careful prompt is still a rival.** It asks a smaller model once, answers three to five times as fast, and
  approved fewer false claims: 16 of 208 against 21. It pays with the true ones. It kept 141 of 211, and Proofline 192.
- **It missed its target for speed.** The slowest twentieth of the checks should have become 40% faster. On the fresh
  pairs it is 27%, and over all three sets nothing, because only second questions got cheaper.
- **The checks are worth having, mostly for what they were built for.** On four fresh sets of résumé and plant claims,
  4 of 153 false claims were approved with them and 12 by the grounding model alone. On claims about Wikipedia they stop
  no more false ones, 25 of 300 against 24. There they help with the true ones: in the newest sample 172 verdicts are
  right with them and 162 without.
- **On plant tools the checks decide the result**: 40 of 40 calls right with them, 16 without. These questions have the
  same author as the checks.
- **On forms by strangers it is careful, and it misses who is meant.** On 25 pages it had never seen, it entered 77 of 91
  known answers, none of them wrongly, sent nothing and ticked no consent box. But it also put the applicant's own details
  into 7 fields that it should have left open. 6 of them ask about somebody else, such as the parents.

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

**In the browser.** [The site](https://snehpatel21.github.io/proofline/) needs no key and no account. It opens with a
tool call that reports the wrong boiler, and you can follow every verdict from step to step. On *Break my AI* you can try
to fool the checks with lines of your own. The checks run live in the page. A language model does not, so verdicts that
need one are recorded runs and are marked as such.

**With a line of your own, complete.** Open an issue with
[this form](https://github.com/SnehPatel21/proofline/issues/new?template=break-it.yml). When the maintainer lets it run,
the whole system reads your claim on GitHub's own machine and answers below the issue. Issues are public, so please use
invented examples only.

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
proofline run --split probe4 --approach A,B,C --trials 3 --fresh --out runs/mine
proofline diff runs/v0.4/probe4-C-t1.json runs/mine/probe4-C-t1.json
proofline boundaries && proofline planted      # the generated tests, a few seconds without a model
proofline report && proofline gate
```

## Break it again

The best test of Proofline is one that its author has never seen. Write some claims, keep them to yourself, and send only
their fingerprint: `proofline seal claims.jsonl --name my-set` prints it. Once it is committed here, you send the file. It
is run a single time, and the result is published however it turns out.
[This form](https://github.com/SnehPatel21/proofline/issues/new?template=sealed-set.yml) takes you through it. Nobody has
sent a set yet.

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
- **The labels of our own cases have one author.** An AI assistant drafted the cases and labelled them, and no second
  person has checked them. Blind sheets for that are in [review](review). Only VitaminC and RAGTruth were labelled by
  other people, and they hold no résumé lines.
- **It still approves false claims**, as the table above shows. Read the sentence it points to before you rely on a claim.
- **A sum can stop the model and never correct it.** The model refused "fewer than 41" for 40 deaths, and that refusal
  stands.
- **It reads English only.**
- **A refusal is more reliable than its kind.** Whether a record contradicts a claim or is only silent is often a matter
  of opinion, and the model behind that choice is small.
- The résumés and plant data are invented, and the forms are our own or practice pages by strangers. Nothing here has met
  a real applicant or a real plant.

## Who did what

Sneh Patel set the task and owns the project, and Keel, the plant logbook, is their earlier work. An AI coding
assistant wrote most of the code, the cases and this text under their direction. The 24 starter cases and the first form
came with the assignment. VitaminC and RAGTruth are the work of their authors, and version 0.4 answers a review by a
reader from outside.

## Licence

The code, the texts and the cases written for this project are under the [MIT licence](LICENSE). It does not cover what
belongs to others:

- [starter](starter) came with the assignment, which states no licence.
- The samples of VitaminC (Schuster, Fisch and Barzilay, NAACL 2021) in [benchmark](benchmark) and the runs on them are
  under CC BY-SA 3.0.
- RAGTruth (Niu and others, ACL 2024) is under the MIT licence, but the news, web pages and reviews it quotes belong to
  others. This repository holds labels and fingerprints of its sample and none of the texts.
- The site is built with React and Next.js (MIT) and shows IBM Plex (SIL Open Font License). Its checks run in
  [Pyodide](https://github.com/pyodide/pyodide) (MPL 2.0).
- Granite Guardian, Qwen and the DeBERTa inference model are under Apache 2.0. None of their weights are in this
  repository.
