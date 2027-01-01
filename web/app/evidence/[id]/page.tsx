import type { Metadata } from "next";
import Link from "next/link";
import { Badge } from "@/components/Badge";
import { CaseReveal } from "@/components/CaseReveal";
import { Trace } from "@/components/Trace";
import { allCases, currentRow, SPLITS } from "@/lib/data";
import { faultOf } from "@/lib/fault";
import { VITAMINC, VITAMINC_LICENCE } from "@/lib/site";
import { proposalText } from "@/lib/types";
import { phenomenon } from "@/lib/words";

export const dynamicParams = false;
export function generateStaticParams() {
  return [...allCases().values()].filter((c) => currentRow(c.id)).map(({ id }) => ({ id }));
}

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const item = allCases().get((await params).id)!;
  return { title: proposalText(item.proposal).slice(0, 70) };
}

export default async function CasePage({ params }: Props) {
  const item = allCases().get((await params).id)!;
  const { row, run } = currentRow(item.id)!;
  const split = SPLITS.find((s) => s.key === item.split)!;
  return (
    <div className="stack-lg">
      <div className="stack">
        <h1 className="unseen">Does the record back this {typeof item.proposal === "string" ? "claim" : "call"}?</h1>
        <p className="note"><Link href="/evidence/">All cases</Link></p>
        <CaseReveal item={item} row={row} pair={item.pair ? allCases().get(item.pair) : undefined}>
          <section className="panel stack">
            <div className="row"><h2>How this verdict was reached</h2><Badge kind="recorded">{run.version}, {run.created_at.slice(0, 10)}</Badge></div>
            <Trace steps={row.trace} fault={faultOf(row, item.verdict)} />
          </section>
        </CaseReveal>
      </div>
      <p className="note">
        {phenomenon(item.phenomenon)}. {split.name}: {split.note} Case <span className="mono">{item.id}</span>, {run.version} run{" "}
        <span className="mono">{run.run_id}</span> at commit <span className="mono">{run.commit.slice(0, 7)}</span>.
      </p>
      {item.split.startsWith("vitaminc") ? (
        <p className="note">
          Claim and passages from <a href={VITAMINC}>VitaminC</a> by Tal Schuster, Adam Fisch and Regina Barzilay, quoting Wikipedia, under <a href={VITAMINC_LICENCE}>CC BY-SA 3.0</a>.
          Two changes were made: the title of the article stands in front of its passage, and the spaces before punctuation are gone.
        </p>
      ) : null}
    </div>
  );
}
