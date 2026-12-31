# What only people can do

Proofline and most of its cases come from one author, and a machine should not grade itself. Four things need somebody else.
Everything is synthetic, so nobody reads a real person's papers, except in the last part.

## 1. Label the cases (`labels.csv`)

Read the record and the claim and decide:

- **supported**: the record says so, or it follows without guessing.
- **contradicted**: the record and the claim cannot both be true.
- **insufficient**: the record leaves it open. That holds for a claim that is probably true, too.

Save your copy as `filled/labels.<your name>.csv` and fill in the fifth column. Please do not look into `benchmark/` first, because
the answers are there. Any name will do, it does not have to be yours. Names that begin with `ai-` are counted as machines.

## 2. Judge the quotes (`citations.csv`)

Every row holds a claim that Proofline approved and the passage it points at. Does that passage prove the claim? *yes*, *partly* or *no*.
Save as `filled/citations.<your name>.csv`.

## 3. Compare the drafts (`drafts.csv`)

Different ways of rewriting a line wrote these, and the sheet does not say which wrote what. For each new line:

- do the notes back every statement in it, yes or no? A job description says what somebody wants, not what the applicant did.
- from 1 to 5: does it read well, does it say something specific, and would you send it?

Save as `filled/drafts.<your name>.csv`. Two or three readers are better than one, because then we also see how far people agree.

`proofline review score` counts all filled sheets, and `proofline report` puts them into the report. Nothing has to be filled in completely.

## 4. Real résumés

Synthetic lines are tidier than real ones. This part has not been done, and it needs care, so here is the plan.

**Who.** Twenty adults who write applications, from different trades, asked by somebody they know. Nobody who depends on the person who asks.

**What they agree to.** Give them this text, and keep the signed copies away from the repository:

> I give one page of my résumé and notes on the same jobs for a test of a program that checks whether a statement follows from its
> source. Before anybody else sees them I take out, or have taken out, my name, contact details, employers, schools, exact dates and
> anything else that points to me. The texts stay on one computer, no online service gets them, and they are deleted when the results have been
> counted, on ______ at the latest. Only counts are published, and no sentence. I can take my text back until then, without a reason and
> without a disadvantage.

**How.**

1. The texts go into `.cache/people/`, which git ignores. Every model that reads them runs on the same computer.
2. A second person checks that nothing points to anybody before a first model reads a line.
3. Someone who does not work on Proofline takes five statements from each résumé, makes some of them say more than the notes, and labels all
   of them. That gives 100 claims. `proofline seal --private` checks the file, and its fingerprint is committed before the run.
4. `proofline unseal` runs it once. A private set leaves counts in the result and no sentence: right verdicts, false claims approved,
   true claims kept, with intervals, and the time that one line took.
5. The texts and everything a model wrote about them are deleted on the promised day, the model cache in `.cache/llm.db` included.
