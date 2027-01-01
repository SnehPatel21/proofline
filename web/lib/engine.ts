"use client";

import { useEffect, useState } from "react";
import { BASE } from "./site";
import type { Case, Claim, Quote, Stage, Verdict } from "./types";

export type Decision = { verdict: Verdict; claims: Claim[]; action: string; question: string | null; warnings: string[]; notes: string[]; error: string | null; trace?: Stage[] };
export type Addition = { start: number; end: number; text: string; quote: Quote | null };
type Ask = { kind: "verify"; case: Pick<Case, "proposal" | "evidence" | "citations" | "domain"> } | { kind: "additions"; original: string; text: string; evidence: Record<string, string> } | { kind: "versions"; evidence: Record<string, string> };
type Status = "loading" | "ready" | "failed";

let worker: Worker | undefined;
let status: Status = "loading";
let next = 0;
const waiting = new Map<number, { done: (value: { result: unknown; ms: number }) => void; fail: (reason: Error) => void }>();
const watchers = new Set<(status: Status) => void>();

function start(): Worker {
  if (worker) return worker;
  worker = new Worker(`${BASE}/engine/worker.mjs`, { type: "module" });
  const settle = (value: Status) => { status = value; watchers.forEach((w) => w(value)); };
  worker.onmessage = ({ data }) => {
    if (data.ready) return settle("ready");
    if (data.failed) return settle("failed");
    const entry = waiting.get(data.id);
    waiting.delete(data.id);
    if (data.error) entry?.fail(new Error(data.error)); else entry?.done(data);
  };
  worker.onerror = () => settle("failed");
  return worker;
}

/** Asks the Python code that runs in this browser tab. */
export function ask<T>(question: Ask): Promise<{ result: T; ms: number }> {
  return new Promise((done, fail) => {
    const id = next++;
    waiting.set(id, { done: done as (value: { result: unknown; ms: number }) => void, fail });
    start().postMessage({ id, ask: question });
  });
}

export function useEngine(): Status {
  const [now, setNow] = useState<Status>(status);
  useEffect(() => {
    start();
    setNow(status);
    watchers.add(setNow);
    return () => { watchers.delete(setNow); };
  }, []);
  return now;
}
