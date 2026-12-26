import type { LngLat, Route } from "../types";

/** Where the truck is after `hour` hours of driving, following the drawn road line. */
export function truckLocator(route: Route): (hour: number) => LngLat {
  const line = route.segments.flatMap((s, i) => (i ? s.coordinates.slice(1) : s.coordinates));
  const along = [0];
  for (let i = 1; i < line.length; i++) {
    const [ax, ay] = line[i - 1];
    const [bx, by] = line[i];
    const squeeze = Math.cos(((ay + by) / 2) * (Math.PI / 180));
    along.push(along[i - 1] + Math.hypot((bx - ax) * squeeze, by - ay));
  }
  const stops = route.checkpoints;
  const last = stops[stops.length - 1];

  return (hour) => {
    let share = 1;
    if (hour < last.hour) {
      const next = Math.max(1, stops.findIndex((s) => s.hour > hour));
      const a = stops[next - 1];
      const b = stops[next];
      share = (a.mile + ((b.mile - a.mile) * (hour - a.hour)) / (b.hour - a.hour || 1)) / last.mile;
    }
    const target = Math.max(0, share) * along[along.length - 1];
    let lo = 1;
    let hi = line.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (along[mid] < target) lo = mid + 1;
      else hi = mid;
    }
    const t = Math.min(1, (target - along[lo - 1]) / (along[lo] - along[lo - 1] || 1));
    return [line[lo - 1][0] + (line[lo][0] - line[lo - 1][0]) * t, line[lo - 1][1] + (line[lo][1] - line[lo - 1][1]) * t];
  };
}
