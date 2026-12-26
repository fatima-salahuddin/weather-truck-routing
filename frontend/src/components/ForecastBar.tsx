import { useEffect, useRef, useState } from "react";
import { clock } from "../lib/format";
import { LEVELS } from "../lib/risk";
import type { HeatLayer, Plan } from "../types";

const HOURS = 48;
const HOURS_PER_SECOND = 4;
const LAYERS: { id: HeatLayer; name: string }[] = [
  { id: "all", name: "All" },
  { id: "wind", name: "Wind" },
  { id: "rain", name: "Rain" },
  { id: "snow", name: "Snow" },
];

interface Props {
  plan: Plan;
  ready: boolean;
  error: string | null;
  hour: number;
  layer: HeatLayer;
  onHour: (hour: number) => void;
  onLayer: (layer: HeatLayer) => void;
  onRetry: () => void;
}

/** The 0-48 hour slider, playback, layer choice and legend for the heatmap. */
export function ForecastBar({ plan, ready, error, hour, layer, onHour, onLayer, onRetry }: Props) {
  const [playing, setPlaying] = useState(false);
  const latest = useRef(hour);
  latest.current = hour;

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    let previous = performance.now();
    const step = (now: number) => {
      // Cap the gap so returning to a background tab does not jump ahead.
      const next = latest.current + (Math.min(100, now - previous) / 1000) * HOURS_PER_SECOND;
      previous = now;
      onHour(Math.min(HOURS, next));
      if (next >= HOURS) setPlaying(false);
      else frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [playing, onHour]);

  const when = new Date(new Date(plan.departure).getTime() + hour * 3600_000);
  const label = `${clock(when, plan.time_zone, true)}, ${hour < 0.05 ? "departure" : `${Math.round(hour)} h after departure`}`;

  return (
    <section className="forecast" aria-label="Weather heatmap forecast">
      <div className="forecast-top">
        <p className="forecast-time">
          <strong>{clock(when, plan.time_zone, true)}</strong>
          <span>{hour < 0.05 ? "At departure" : `+${Math.round(hour)} h`}</span>
        </p>
        <div className="layers" role="group" aria-label="Heatmap shows">
          {LAYERS.map(({ id, name }) => (
            <button key={id} type="button" aria-pressed={layer === id} onClick={() => onLayer(id)}>
              {name}
            </button>
          ))}
        </div>
      </div>
      <div className="forecast-slider">
        <button
          type="button"
          className="play"
          disabled={!ready}
          aria-label={playing ? "Pause forecast" : "Play forecast"}
          onClick={() => {
            if (!playing && hour >= HOURS) onHour(0);
            setPlaying(!playing);
          }}
        >
          <svg viewBox="0 0 16 16" aria-hidden="true">
            {playing ? <path d="M3 2h4v12H3zM9 2h4v12H9z" /> : <path d="M4 2l10 6-10 6z" />}
          </svg>
        </button>
        <div className="track">
          <input
            type="range"
            min={0}
            max={HOURS}
            step={0.25}
            value={hour}
            aria-label="Forecast hour"
            aria-valuetext={label}
            onChange={(e) => {
              setPlaying(false);
              onHour(Number(e.target.value));
            }}
          />
          <div className="ticks" aria-hidden="true">
            {[0, 12, 24, 36, 48].map((h) => (
              <span key={h}>{h} h</span>
            ))}
          </div>
        </div>
      </div>
      {error ? (
        <p className="heat-status" role="alert">
          {error}{" "}
          <button type="button" className="link" onClick={onRetry}>
            Load heatmap again
          </button>
        </p>
      ) : !ready ? (
        <p className="heat-status" role="status">Loading the 48-hour heatmap</p>
      ) : (
        <ul className="legend" aria-label="Risk colours">
          {LEVELS.map(({ name, color }) => (
            <li key={name}>
              <i style={{ background: color }} />
              {name}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
