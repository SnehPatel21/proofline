import type { Rate } from "@/lib/types";

export type Bar = { key: string; name: string; rate: Rate; main?: boolean };
const percent = (x: number) => `${(x * 100).toFixed(1)}%`;

/** Horizontal bars on a 0 to 100% scale with a 95% interval. The value is written out, so colour carries nothing alone. */
export function Bars({ bars, label }: { bars: Bar[]; label: string }) {
  return (
    <div className="chart" role="list" aria-label={label}>
      {bars.map(({ key, name, rate, main }) => {
        const [low, high] = rate.interval95 ?? [0, 0];
        const share = rate.rate ?? 0;
        return (
          <div key={key} role="listitem" tabIndex={0} className={`bar-row tip ${main ? "main" : ""}`}
            aria-label={`${name}: ${rate.count} of ${rate.of}, 95% interval ${percent(low)} to ${percent(high)}`}>
            <span className="bar-name">{name}</span>
            <span className="track" aria-hidden="true">
              <span className="bar" style={{ width: percent(share) }} />
              <span className="whisker" style={{ left: percent(low), width: percent(Math.max(0, high - low)) }} />
            </span>
            <span className="bar-value" aria-hidden="true">{rate.count}/{rate.of}</span>
            <span className="bubble" aria-hidden="true">{name}: {Math.round(share * 100)}%. With this many cases the true rate could be anywhere from {Math.round(low * 100)}% to {Math.round(high * 100)}%.</span>
          </div>
        );
      })}
    </div>
  );
}
