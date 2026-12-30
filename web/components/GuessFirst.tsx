"use client";

import { useState } from "react";
import { CaseReveal } from "./CaseReveal";
import type { Case, Row } from "@/lib/types";

/** A handful of cases on the front page. The visitor answers before the machine does. */
export function GuessFirst({ items }: { items: { item: Case; row: Row; pair?: Case }[] }) {
  const [index, setIndex] = useState(0);
  const current = items[index % items.length]!;
  return <CaseReveal key={current.item.id} {...current} compact onNext={() => setIndex(index + 1)} />;
}
