import { memo, useState } from "react";
import type { ApiError } from "../api";
import { tomorrowMorning } from "../lib/format";
import type { Place, TripInput } from "../types";
import { PlaceInput } from "./PlaceInput";

const EXAMPLE: { origin: Place; destination: Place } = {
  origin: { label: "Chicago, Illinois", lon: -87.6244, lat: 41.8756 },
  destination: { label: "Denver, Colorado", lon: -104.9849, lat: 39.7392 },
};
const INTERVALS = [10, 25, 50];
const MAX_LOAD = 80_000;

interface Props {
  onSubmit: (trip: TripInput) => void;
  busy: boolean;
  error: ApiError | null;
}

export const TripForm = memo(function TripForm({ onSubmit, busy, error }: Props) {
  const [origin, setOrigin] = useState<Place | null>(null);
  const [destination, setDestination] = useState<Place | null>(null);
  const [departure, setDeparture] = useState(() => tomorrowMorning());
  const [load, setLoad] = useState("42000");
  const [interval, setInterval] = useState(25);
  const [local, setLocal] = useState<Record<string, string>>({});

  const errors: Record<string, string> = { ...error?.fields, ...local };

  const send = (from: Place | null, to: Place | null) => {
    const loadLb = Number(load);
    const found: Record<string, string> = {};
    if (!from) found.origin = "Choose a starting place from the list.";
    if (!to) found.destination = "Choose a destination from the list.";
    if (!departure) found.departure = "Enter a date and time.";
    if (!Number.isInteger(loadLb) || loadLb < 1 || loadLb > MAX_LOAD)
      found.load_lb = `Enter a whole number from 1 to ${MAX_LOAD.toLocaleString("en-US")}.`;
    setLocal(found);
    if (from && to && !Object.keys(found).length) {
      onSubmit({ origin: from, destination: to, departure, loadLb, intervalMi: interval });
    }
  };

  return (
    <form
      className="trip"
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        send(origin, destination);
      }}
    >
      <div className="places">
        <PlaceInput label="From" value={origin} onChange={setOrigin} error={errors.origin} />
        <PlaceInput label="To" value={destination} onChange={setDestination} error={errors.destination} />
      </div>
      <div className="pair">
        <div className="field">
          <label htmlFor="departure">Departure, local time at origin</label>
          <input
            id="departure"
            type="datetime-local"
            value={departure}
            aria-invalid={Boolean(errors.departure)}
            aria-describedby={errors.departure ? "departure-error" : undefined}
            onChange={(e) => setDeparture(e.target.value)}
          />
          {errors.departure && <p className="field-error" id="departure-error">{errors.departure}</p>}
        </div>
        <div className="field">
          <label htmlFor="load">Load weight, lb</label>
          <input
            id="load"
            type="number"
            inputMode="numeric"
            min={1}
            max={MAX_LOAD}
            value={load}
            aria-invalid={Boolean(errors.load_lb)}
            aria-describedby={errors.load_lb ? "load-error" : undefined}
            onChange={(e) => setLoad(e.target.value)}
          />
          {errors.load_lb && <p className="field-error" id="load-error">{errors.load_lb}</p>}
        </div>
      </div>
      <fieldset className="spacing">
        <legend>Check weather every</legend>
        {INTERVALS.map((value) => (
          <label key={value}>
            <input type="radio" name="interval" checked={interval === value} onChange={() => setInterval(value)} />
            <span>{value} mi</span>
          </label>
        ))}
      </fieldset>
      {error && !Object.keys(error.fields).length && (
        <p className="form-error" role="alert">
          {error.message}
        </p>
      )}
      <div className="actions">
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Comparing routes" : "Compare routes"}
        </button>
        <button
          type="button"
          className="secondary"
          disabled={busy}
          onClick={() => {
            setOrigin(EXAMPLE.origin);
            setDestination(EXAMPLE.destination);
            send(EXAMPLE.origin, EXAMPLE.destination);
          }}
        >
          Try Chicago to Denver
        </button>
      </div>
    </form>
  );
});
