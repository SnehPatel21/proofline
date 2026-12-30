"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ALWAYS_SHOW } from "./CaseReveal";
import { Verdict } from "./Verdict";
import type { Verdict as Kind } from "@/lib/types";
import { phenomenon } from "@/lib/words";

export type Entry = { id: string; text: string; call: boolean; split: string; kind: string; label: Kind; said: Kind | "invalid"; asks: string };
const PAGE = 40;

export function CaseList({ entries, splits }: { entries: Entry[]; splits: { key: string; name: string }[] }) {
  const [split, setSplit] = useState("");
  const [kind, setKind] = useState("");
  const [only, setOnly] = useState("");
  const [words, setWords] = useState("");
  const [show, setShow] = useState(false);
  const [limit, setLimit] = useState(PAGE);
  useEffect(() => setShow(localStorage.getItem(ALWAYS_SHOW) === "1"), []);
  useEffect(() => setLimit(PAGE), [split, kind, only, words]);
  const kinds = useMemo(() => [...new Set(entries.map((e) => e.kind))].sort(), [entries]);
  const found = entries.filter((e) => (!split || e.split === split) && (!kind || e.kind === kind) && (!words || e.text.toLowerCase().includes(words.toLowerCase()))
    && (!only || (only === "wrong" ? e.said !== e.label : only === "approved" ? e.said === "supported" : only === "asked" ? e.asks !== "" : e.said !== "supported")));
  const toggle = (on: boolean) => { setShow(on); localStorage.setItem(ALWAYS_SHOW, on ? "1" : "0"); };
  return (
    <div className="stack">
      <div className="filters">
        <label className="field">Search<input type="search" value={words} onChange={(e) => setWords(e.target.value)} /></label>
        <label className="field">Cases<select value={split} onChange={(e) => setSplit(e.target.value)}><option value="">All sets</option>{splits.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}</select></label>
        <label className="field">Kind of mistake<select value={kind} onChange={(e) => setKind(e.target.value)}><option value="">All kinds</option>{kinds.map((k) => <option key={k} value={k}>{phenomenon(k)}</option>)}</select></label>
        <label className="field">Proofline<select value={only} onChange={(e) => { setOnly(e.target.value); if (e.target.value) toggle(true); }}><option value="">Any answer</option><option value="wrong">got it wrong</option><option value="approved">approved it</option><option value="refused">refused it</option><option value="asked">asked a person (review queue)</option></select></label>
        <label className="row" style={{ gap: 8, minHeight: 40, fontSize: 15 }}><input type="checkbox" checked={show} onChange={(e) => toggle(e.target.checked)} />Show the verdicts</label>
      </div>
      <p className="note" aria-live="polite">{found.length === 1 ? "1 case" : `${found.length} cases`}{show ? "" : ". Verdicts are hidden so you can judge for yourself first."}</p>
      <div className="cases">
        {found.slice(0, limit).map((e) => (
          <Link key={e.id} href={`/evidence/${e.id}/`} className="case">
            <span className={`case-text ${e.call ? "mono" : ""}`}>{e.text}</span>
            <span className="case-meta"><span>{phenomenon(e.kind)}</span>{only === "asked" ? <span>{e.asks}</span> : null}</span>
            {show ? <span className="case-side"><Verdict value={e.said} />{e.said !== e.label ? <span className="note">wrong, should be: {e.label === "insufficient" ? "not enough evidence" : e.label}</span> : null}</span> : null}
          </Link>
        ))}
      </div>
      {found.length > limit ? <div><button type="button" className="button" onClick={() => setLimit(limit + PAGE)}>Show {Math.min(PAGE, found.length - limit)} more</button></div> : null}
      {found.length === 0 ? <p>Nothing matches these filters. <button type="button" className="button small" onClick={() => { setSplit(""); setKind(""); setOnly(""); setWords(""); }}>Clear them</button></p> : null}
    </div>
  );
}
