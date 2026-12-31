# The benchmark

A case holds a few source texts, the sources that are cited, and one proposal: a résumé line, a sentence from an
assistant, or a tool call. Its label says whether the sources support the proposal, contradict it, or leave it open.
Cases and answers are in separate files, and a run opens the answers only after every prediction exists.

| Set | Size | Where it comes from | What it is good for now |
| --- | ---: | --- | --- |
| development | 72 pairs | written before any checker existed | writing the checks |
| validation | 24 pairs | same | choosing between versions |
| test | 24 pairs | same, locked | one look per version. v0.1 used the first |
| probe | 40 pairs | written after v0.1 was frozen | development since then |
| stress | 145 lines | trades the benchmark never mentions, written to break v0.2 | development |
| vitaminc-dev | 60 pairs | VitaminC, claims by other people | development |
| probe2 | 40 pairs | written after v0.2 was frozen, on the same plan as probe | it measured v0.2, and is development data since then |
| vitaminc | 100 pairs | VitaminC's own test file, drawn after v0.2 was frozen | the same |
| brief | 50 pairs | the examples in the task and more like them: a product and its kind, two facts joined into one | development |
| long | 22 pairs | lines that make several claims, one of them wrong | development |
| probe3 | 40 pairs | written after v0.3 was frozen, on the same plan as probe and probe2, with more lines that have no verb or make several claims | it measured v0.3, and is development data since then |
| vitaminc2 | 100 pairs | the next random sample of VitaminC's test file, drawn after v0.3 was frozen | the same |
| aimed | 30 pairs | written after v0.3 was frozen and probe3 had shown no lead over v0.2. It holds only the kinds of line that v0.3 was changed for | it asked whether those changes work on new lines, and is development data since then |
| ragtruth-dev | 48 sentences | [RAGTruth](https://github.com/ParticleMedia/RAGTruth): sentences that language models wrote about a text, marked by annotators. From its training half | development |
| **probe4** | 40 pairs | written after v0.4 was frozen, on the same plan as the three before it | **it measures v0.4** |
| **vitaminc3** | 100 pairs | the next random sample of VitaminC's test file, drawn after v0.4 was frozen | **the same** |
| **ragtruth** | 139 sentences | RAGTruth's test half, drawn after v0.4 was frozen | **the same** |

The two halves of a pair share their sources and differ in one detail, and they have different labels. Getting only one
half right can be luck, so the report counts pairs too.

## Who wrote the labels

The cases in `source/` are invented. An AI assistant drafted them and gave them their labels, with a reason for each.
**No second person has checked them yet.** `proofline review sheets` writes blind sheets for that, and `proofline review
score` works out how far two people agree. The checks have the same origin as these cases, which makes the older sets look
easier than they are: [DECISIONS.md](../DECISIONS.md) shows by how much.

The claims in the VitaminC sets were written and labelled by people who have nothing to do with this project. In RAGTruth
language models wrote the sentences, and annotators who were paid by its authors marked what the source does not carry.

[review/README.md](../review/README.md) says what people can do here in half an hour: label cases, judge quotes, or compare
drafts without knowing who wrote them.

## Rules

- A family is never split between two sets. The hash of its name decides where it goes, so nobody picks the locked ones.
- Case IDs are hashes. They carry no label, no order and no family name, and a test searches the package for them.
- The locked test opens only with a flag and a clean working tree. Each opening is written to `test-openings.jsonl`.
- The answers have a fingerprint too, and the release manifest holds both. A label that changes afterwards blocks the release.
- A set is fresh once. When its failures have shaped a version, it counts as development data.

## Adding a pair

Write the pair in `source/`, as in the file's first lines, and run `python benchmark/build.py`. `--check` compares the
committed files with their source.

## A set that nobody here has seen

The best test comes from somebody who does not show it before. The form *Send a hidden set* on GitHub explains it: the author
writes the claims and labels and publishes only a fingerprint of the file. `proofline seal` checks the file and notes the
fingerprint, which is committed first. Then the author hands the file over, and `proofline unseal` runs it once and
publishes everything, however it went. Nobody has sent one yet.

## Sentences without their texts

RAGTruth is free to use (Niu et al., ACL 2024, MIT licence), and the news, web pages and reviews in it belong to others.
So `answers.ragtruth*.jsonl` name the response, the place of the sentence and the label, and no text is kept here. With a
copy of the corpus, [ragtruth.py](ragtruth.py) builds the same cases again, and [external.json](external.json) holds the
fingerprint to compare them with.

## Licence of the VitaminC files

`cases.vitaminc*.jsonl` and `answers.vitaminc*.jsonl` are adapted from
[VitaminC](https://github.com/TalSchuster/VitaminC) by Tal Schuster, Adam Fisch and Regina Barzilay (NAACL 2021), which
quotes Wikipedia. They are licensed under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). Two things
were changed: the title of the article stands in front of its passage, and the spaces before punctuation are gone. Each
answer names the original row and the Wikipedia revision. [external.py](external.py) shows how the sample is drawn.
