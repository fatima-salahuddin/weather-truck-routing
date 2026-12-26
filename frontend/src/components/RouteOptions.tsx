import { memo, useEffect, useRef } from "react";
import { duration, miles } from "../lib/format";
import { LEVELS } from "../lib/risk";
import type { Level, Plan, Route } from "../types";

interface Props {
  plan: Plan;
  selectedId: string;
  onSelect: (id: string) => void;
}

export const RouteOptions = memo(function RouteOptions({ plan, selectedId, onSelect }: Props) {
  const { recommendation, routes } = plan;
  const ranked = recommendation.ranking.map((id) => routes.find((r) => r.id === id)!);
  const { travel_advised, caution } = recommendation;

  // On a phone the answer appears below the form, so bring it into view.
  const section = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!window.matchMedia("(max-width: 860px)").matches) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    section.current?.scrollIntoView({ block: "start", behavior: still ? "auto" : "smooth" });
  }, [plan]);

  return (
    <section ref={section} className="options" aria-labelledby="options-title">
      <div className={`verdict${!travel_advised ? " verdict-stop" : caution ? " verdict-caution" : ""}`}>
        <h2 id="options-title">
          {travel_advised ? `Take Route ${recommendation.route_id}${caution ? ", with caution" : ""}` : "Do not travel at this time"}
        </h2>
        <p>{recommendation.reason}</p>
        {caution && <p className="caution">{caution}</p>}
      </div>
      <ol className="routes">
        {ranked.map((route) => (
          <li key={route.id}>
            <button type="button" className="route" aria-pressed={route.id === selectedId} onClick={() => onSelect(route.id)}>
              <span className="route-head">
                <span className="shield">{route.id}</span>
                <span className="route-roads">
                  {route.roads.join(", ") || "Local roads"}
                  {route.via && ` via ${route.via}`}
                </span>
                <span className="route-time">{duration(route.summary.hours)}</span>
              </span>
              <RiskStrip route={route} />
              <span className="route-facts">
                <span>{miles(route.summary.distance_mi)}</span>
                <span>Average risk {route.summary.average_risk.toFixed(1)} of 4</span>
                <span>{riskMiles(route)}</span>
              </span>
            </button>
          </li>
        ))}
      </ol>
      {routes.length < 3 && (
        <p className="hint">Only {routes.length === 1 ? "one route" : "two routes"} on clearly different roads could be found for this trip.</p>
      )}
      {!routes[0].truck_profile && (
        <p className="hint">This trip uses car routing at truck speeds. Check bridge heights and truck restrictions.</p>
      )}
    </section>
  );
});

function riskMiles(route: Route): string {
  const parts = [4, 3, 2, 1]
    .filter((level) => route.summary.miles_by_level[level] >= 0.5)
    .map((level) => `${miles(route.summary.miles_by_level[level])} ${LEVELS[level].name}`);
  return parts.join(", ") || "All miles Low";
}

/** The trip as a straight line: each stretch is drawn to scale in its risk colour. */
function RiskStrip({ route }: { route: Route }) {
  const runs: { level: Level; from: number; length: number }[] = [];
  for (const { level, mile, stretch_mi } of route.checkpoints) {
    const last = runs[runs.length - 1];
    if (last?.level === level) last.length += stretch_mi;
    else runs.push({ level, from: mile, length: stretch_mi });
  }
  return (
    <span className="strip" aria-hidden="true">
      {runs.map((run) => (
        <span key={run.from} style={{ flexGrow: run.length, background: LEVELS[run.level].color }} />
      ))}
    </span>
  );
}
