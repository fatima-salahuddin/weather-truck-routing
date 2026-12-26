import { describe, expect, it } from "vitest";
import type { Checkpoint, Corridor, LngLat, Route } from "../types";
import { clock, duration, perHour, tomorrowMorning } from "./format";
import { buildHeatGrid, NEIGHBOURS, roadPoints } from "./heatgrid";
import { truckLocator } from "./truck";

const stop = (mile: number, hour: number) => ({ mile, hour }) as Checkpoint;

describe("truckLocator", () => {
  const route = {
    segments: [
      { level: 0, coordinates: [[-100, 40], [-98, 40]] },
      { level: 1, coordinates: [[-98, 40], [-96, 40]] },
    ],
    checkpoints: [stop(0, 0), stop(50, 2), stop(100, 3)],
  } as unknown as Route;
  const at = truckLocator(route);

  it("follows arrival times, not a constant speed", () => {
    expect(at(0)[0]).toBeCloseTo(-100);
    expect(at(1)[0]).toBeCloseTo(-99);
    expect(at(2.5)[0]).toBeCloseTo(-97);
  });
  it("waits at the destination after arrival", () => expect(at(40)[0]).toBeCloseTo(-96));
});

describe("format", () => {
  it("writes durations", () => {
    expect(duration(16.164)).toBe("16 h 10 min");
    expect(duration(1.9999)).toBe("2 h");
    expect(duration(0.5)).toBe("30 min");
  });
  it("starts with tomorrow morning, across a year end", () => {
    expect(tomorrowMorning(new Date(2026, 11, 31, 23, 30))).toBe("2027-01-01T08:00");
  });
  it("never rounds a rate up to a limit it has not reached", () => {
    expect(perHour(0.098)).toBe("0.098 in/hr");
    expect(perHour(0.496)).toBe("0.496 in/hr");
    expect(perHour(0.1)).toBe("0.10 in/hr");
  });
  it("shows a time in the place's own zone", () => {
    expect(clock("2026-12-26T18:15:00Z", "America/Denver")).toBe("Sat 11:15 AM MST");
  });
});

describe("buildHeatGrid", () => {
  const points: LngLat[] = [];
  for (let x = -100; x <= -96; x++) for (let y = 39; y <= 41; y++) points.push([x, y]);
  const corridor: Corridor = { step_deg: 1, radius_mi: 40, points };
  const routes = [{ checkpoints: [{ lon: -100, lat: 40 }, { lon: -96, lat: 40 }] }] as unknown as Route[];
  const grid = buildHeatGrid(corridor, roadPoints(routes));
  const latitudeOf = (row: number) => 41 - ((row + 0.5) / grid.height) * 2; // close enough over two degrees

  it("gives every pixel shares that add up to one", () => {
    expect(grid.pixels.length).toBeGreaterThan(1000);
    let furthest = 0;
    for (let p = 0; p < grid.pixels.length; p++) {
      const shares = grid.weight.slice(p * NEIGHBOURS, (p + 1) * NEIGHBOURS);
      furthest = Math.max(furthest, Math.abs(shares.reduce((a, b) => a + b, 0) - 1));
    }
    expect(furthest).toBeLessThan(1e-5);
  });
  it("weights the closest forecast point most", () => {
    const first = Array.from(grid.weight.slice(0, NEIGHBOURS));
    expect(first).toEqual([...first].sort((a, b) => b - a));
  });
  it("colours only the band around the road", () => {
    const miles = Array.from(grid.pixels, (p) => Math.abs(latitudeOf(Math.floor(p / grid.width)) - 40) * 69);
    expect(miles.reduce((a, b) => Math.max(a, b), 0)).toBeLessThan(42);
  });
  it("works with fewer points than neighbours", () => {
    const one = buildHeatGrid({ ...corridor, points: [[-100, 40], [-99, 40.5]] }, roadPoints(routes));
    expect(one.weight.every(Number.isFinite)).toBe(true);
  });
});
