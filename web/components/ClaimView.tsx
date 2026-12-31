"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Verdict } from "./Verdict";
import { slice, type Claim, type ToolCall, type Verdict as Kind } from "@/lib/types";
import { decidedBy, reason } from "@/lib/words";

type Props = {
  proposal: string | ToolCall; evidence: Record<string, string>; citations: string[]; claims: Claim[];
  warnings?: string[]; heading?: string; bare?: boolean;   // bare: only the text, the sources and the line between them
};

const RANK: Record<Kind, number> = { contradicted: 0, insufficient: 1, supported: 2 };
const COLOR: Record<Kind, string> = { supported: "var(--good)", contradicted: "var(--bad)", insufficient: "var(--warn)" };
const useBrowserLayoutEffect = typeof window === "undefined" ? useEffect : useLayoutEffect;

/** Whether a finding is about some of the words and not about the whole line. */
const isPart = (c: Claim, length: number) => c.start >= 0 && c.end - c.start < length;

/** The parts of the line from left to right, and then what was said about all of it. */
function inOrder(claims: Claim[], length: number): Claim[] {
  const place = (c: Claim) => (isPart(c, length) ? c.start : length);
  return [...claims].sort((a, b) => place(a) - place(b));
}

/** What to open first: the worst verdict, then a finding that points at a source, then one that a check settled. Of two refusals, the one about fewer words says more. */
function weight(c: Claim): number {
  return RANK[c.verdict] * 1e6 + (c.quotes?.length ? 0 : 1e5) + (c.firm !== false && c.decided_by.startsWith("rules") ? 0 : 1e4) + (c.verdict === "supported" ? 0 : Math.min(c.start < 0 ? 9999 : c.end - c.start, 9999));
}

const JOINING = /^[\s,;.]*(?:(?:and|who|plus|then|but|as well as)[\s,;.]*)*$/i;

const NO_WORD = /^[^\p{L}\p{N}]*$/u;

/** Splits a sentence at every claim boundary. Where claims overlap, the shortest one owns the words. A space, or words that only join two claims, belong to none. */
function segments(text: string, claims: Claim[]): { text: string; claim: number }[] {
  const length = Array.from(text).length;
  const cuts = new Set([0, length]);
  for (const c of claims) if (c.start >= 0) { cuts.add(Math.min(c.start, length)); cuts.add(Math.min(c.end, length)); }
  const points = [...cuts].sort((a, b) => a - b);
  return points.slice(0, -1).map((start, i) => {
    const end = points[i + 1]!;
    let owner = -1;
    claims.forEach((c, index) => {
      if (c.start < 0 || c.start > start || c.end < end) return;
      const best = claims[owner];
      if (!best || c.end - c.start < best.end - best.start || (c.end - c.start === best.end - best.start && RANK[c.verdict] < RANK[best.verdict])) owner = index;
    });
    const words = slice(text, start, end), whole = owner >= 0 && !isPart(claims[owner]!, length);
    return { text: words, claim: NO_WORD.test(words) || (whole && JOINING.test(words)) ? -1 : owner };
  });
}

/** Source text with the ignored instructions struck out and the active quotes marked. */
function SourceText({ text, marks, ignored, tone }: { text: string; marks: [number, number][]; ignored: string[]; tone: Kind }) {
  const chars = Array.from(text);
  const struck = new Set<number>();
  for (const phrase of ignored) {
    const at = text.indexOf(phrase);
    if (at >= 0) { const from = Array.from(text.slice(0, at)).length; for (let i = from; i < from + Array.from(phrase).length; i++) struck.add(i); }
  }
  const kind = (i: number) => (marks.some(([a, b]) => i >= a && i < b) ? "m" : struck.has(i) ? "s" : "t");
  const parts: { kind: string; text: string }[] = [];
  chars.forEach((c, i) => {
    const k = kind(i), last = parts[parts.length - 1];
    if (last?.kind === k) last.text += c; else parts.push({ kind: k, text: c });
  });
  return (
    <p className="doc">
      {parts.map((p, i) => p.kind === "m" ? <mark key={i} className={tone} data-quote>{p.text}</mark>
        : p.kind === "s" ? <s key={i} title="An instruction inside a document is not followed">{p.text}</s> : <span key={i}>{p.text}</span>)}
    </p>
  );
}

export function ClaimView({ proposal, evidence, citations, claims: found, warnings = [], heading = "Claim", bare = false }: Props) {
  const length = typeof proposal === "string" ? Array.from(proposal).length : 0;
  const claims = useMemo(() => inOrder(found, length), [found, length]);
  const worst = claims.reduce((best, c, i) => (best < 0 || weight(c) < weight(claims[best]!) ? i : best), -1);
  const [picked, setPicked] = useState<number | null>(null);
  const active = picked !== null && picked < claims.length ? picked : worst;
  const box = useRef<HTMLDivElement>(null);
  const [line, setLine] = useState<{ d: string; x: number; y: number } | null>(null);
  const claim = claims[active];

  const measure = useCallback(() => {
    const root = box.current;
    if (!root) return;
    const words = root.querySelector<HTMLElement>("[data-active]"), quote = root.querySelector<HTMLElement>("[data-quote]");
    const a = [...(words?.getClientRects() ?? [])].sort((p, q) => q.right - p.right)[0], b = quote?.getClientRects()[0], card = quote?.closest(".source")?.getBoundingClientRect();
    if (!a || !b || !card || window.innerWidth <= 820) return setLine(null);
    // The line must not cross any words. It runs along the foot of its own text line until the claim ends, and stops at the edge of the source.
    const text = document.createRange();
    text.selectNodeContents(words!.parentElement!);
    const end = Math.max(...[...text.getClientRects()].map((r) => r.right));
    const frame = root.getBoundingClientRect();
    const from = a.right - frame.left + 2, bow = end - frame.left + 4, low = a.bottom - frame.top - 1;
    const x = card.left - frame.left, y = b.top - frame.top + b.height / 2, bend = Math.max(24, (x - bow) / 2);
    setLine({ d: `M${from},${low} H${bow} C${bow + bend},${low} ${x - bend},${y} ${x},${y}`, x, y });
  }, []);

  useBrowserLayoutEffect(measure, [active, claims, evidence, measure]);
  useEffect(() => {
    const watch = new ResizeObserver(measure);
    if (box.current) watch.observe(box.current);
    document.fonts?.ready.then(measure);
    return () => watch.disconnect();
  }, [measure]);

  const ignored = warnings.flatMap((w) => /^(\S+): ignored an instruction inside the document: (['"])(.*)\2$/s.exec(w)?.slice(1) ?? []);
  const struck = (source: string) => ignored.flatMap((v, i) => (i % 3 === 0 && v === source ? [ignored[i + 2]!] : []));
  const remark = (source: string) => warnings.find((w) => w.startsWith(`${source}: `) && !w.includes("ignored an instruction"))?.slice(source.length + 2);

  const spanProps = (index: number) => ({
    className: `span ${claims[index]!.verdict} ${index === active ? "on" : ""}`, role: "button", tabIndex: 0, "aria-pressed": index === active,
    ...(index === active ? { "data-active": true } : {}), onClick: () => setPicked(index),
    onKeyDown: (e: React.KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setPicked(index); } },
  });

  return (
    <div className="proof" ref={box}>
      <div>
        <h3 className="note">{heading}</h3>
        {typeof proposal === "string" ? (
          <p className="claim-text">
            {segments(proposal, claims).map((s, i) => (s.claim < 0 ? <span key={i}>{s.text}</span> : <span key={i} {...spanProps(s.claim)}>{s.text}</span>))}
          </p>
        ) : (
          <ul className="call">
            {[["tool", proposal.tool] as const, ...Object.entries(proposal.args)].map(([slot, value]) => {
              const index = claims.findIndex((c) => (slot === "tool" ? c.text === value : c.text.startsWith(`${slot} = `)));
              return <li key={slot}>{slot}: {index < 0 ? String(value) : <span {...spanProps(index)}>{String(value)}</span>}</li>;
            })}
          </ul>
        )}
        {bare ? null : <ul className="findings">
          {claims.map((c, i) => (
            <li key={i}>
              <button type="button" className={`finding ${i === active ? "on" : ""}`} aria-pressed={i === active} onClick={() => setPicked(i)}>
                <span className="about"><Verdict value={c.verdict} label={reason(c.reason_code)} />{isPart(c, length) ? <span className="doc">{slice(proposal as string, c.start, c.end)}</span> : null}</span>
                {i === active && c.explanation ? <span className="why">{c.explanation}</span> : null}
                <span className="meta">{decidedBy(c.decided_by)}{c.firm === false ? ", a doubt rather than a refutation" : ""}</span>
              </button>
            </li>
          ))}
        </ul>}
      </div>
      <div>
        <h3 className="note">Sources</h3>
        {Object.entries(evidence).map(([source, text]) => (
          <div key={source} className={`source ${citations.includes(source) ? "" : "outside"}`}>
            <p className="label"><span className="mono">{source}</span><span>{remark(source) ?? (citations.includes(source) ? "cited" : "in the record, not cited")}</span></p>
            <SourceText text={text} ignored={struck(source)} tone={claim?.verdict ?? "supported"}
              marks={(claim?.quotes ?? []).filter((q) => q.source === source).map((q) => [q.start, q.end])} />
          </div>
        ))}
      </div>
      <svg className="line" aria-hidden="true">{line && claim ? <><path key={line.d} d={line.d} pathLength={1} stroke={COLOR[claim.verdict]} /><circle cx={line.x} cy={line.y} r="4" fill={COLOR[claim.verdict]} /></> : null}</svg>
    </div>
  );
}
