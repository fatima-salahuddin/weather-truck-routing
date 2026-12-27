import { memo, useEffect, useRef } from "react";
import { clock, perHour } from "../lib/format";
import { causeText, LEVELS } from "../lib/risk";
import type { Route } from "../types";

interface Props {
  route: Route;
  activeStop: number | null;
  onSelect: (routeId: string, index: number) => void;
}

export const Checkpoints = memo(function Checkpoints({ route, activeStop, onSelect }: Props) {
  const activeRow = useRef<HTMLTableRowElement>(null);
  // Braces matter: newer Chrome returns a promise here, and React would treat it as a clean-up function.
  useEffect(() => {
    activeRow.current?.scrollIntoView({ block: "nearest" });
  }, [activeStop]);

  return (
    <section className="stops-list" aria-labelledby="checkpoints-title">
      <h2 id="checkpoints-title" className="section-title">
        Route {route.id} checkpoints
      </h2>
      <table className="checkpoints">
        <thead>
          <tr>
            <th scope="col">Mile</th>
            <th scope="col">Arrive (local)</th>
            <th scope="col">Weather then</th>
            <th scope="col">Risk</th>
          </tr>
        </thead>
        <tbody>
          {route.checkpoints.map((c, i) => (
            <tr
              key={c.mile}
              ref={i === activeStop ? activeRow : undefined}
              className={i === activeStop ? "active" : undefined}
              onClick={() => onSelect(route.id, i)}
            >
              <th scope="row">
                <button type="button" aria-label={`Show mile ${Math.round(c.mile)} on the map`}>
                  {Math.round(c.mile)}
                </button>
              </th>
              <td>{clock(c.eta, c.time_zone)}</td>
              <td>
                Wind {c.wind_mph.toFixed(1)} mph
                {c.gust_mph !== null && <small>gusts {Math.round(c.gust_mph)}</small>}
                {c.rain_in_hr > 0 && <small>rain {perHour(c.rain_in_hr)}</small>}
                {c.snow_in_hr > 0 && <small>snow {perHour(c.snow_in_hr)}</small>}
              </td>
              <td>
                <span className="tag" style={{ background: LEVELS[c.level].color, color: LEVELS[c.level].ink }}>
                  {LEVELS[c.level].name}
                </span>
                {c.load_rule && <small>{causeText(c).split(", ")[1]}</small>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
});
