/** Says where an answer on this page comes from. The three look different, so that a recording is never taken for a live answer. */
const KINDS = {
  checks: { name: "Live deterministic checks", title: "Plain Python code without a model, running in your browser now." },
  model: { name: "Live model verification", title: "The complete system, with its language model, answering now." },
  recorded: { name: "Recorded run", title: "The complete system needs a graphics card. This is what it said when it was run and saved." },
} as const;

export function Badge({ kind, children }: { kind: keyof typeof KINDS; children?: React.ReactNode }) {
  return <span className={`badge ${kind}`} title={KINDS[kind].title}><span>{KINDS[kind].name}</span>{children ? <span className="more">{children}</span> : null}</span>;
}
