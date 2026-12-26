/**
 * Works out which forecast points affect each heatmap pixel, and by how much.
 *
 * This is the slow part of the heatmap, so heatgrid.worker.ts runs it away from the page.
 * It depends only on the corridor, so it is done once per trip.
 */
import type { Corridor, LngLat, Route } from "../types";

export const NEIGHBOURS = 6;
const LONG_SIDE_PX = 340;
const MILES_PER_DEGREE = 69;

export interface HeatGrid {
  width: number;
  height: number;
  /** Map corners: top left, top right, bottom right, bottom left. */
  corners: [LngLat, LngLat, LngLat, LngLat];
  /** Canvas position of each coloured pixel, and how much it fades near the corridor's edge. */
  pixels: Int32Array;
  fade: Float32Array;
  /** NEIGHBOURS entries per pixel: which forecast points to mix, and their shares. */
  index: Int16Array;
  weight: Float32Array;
}

const mercator = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
const inverseMercator = (y: number) => (Math.atan(Math.exp(y)) * 360) / Math.PI - 90;

/** Points every 0.15 degrees or so along the routes, so the corridor has a smooth edge. */
export function roadPoints(routes: Route[]): LngLat[] {
  return routes.flatMap((r) =>
    r.checkpoints.flatMap((b, i, all) => {
      const a = all[i - 1] ?? b;
      const n = Math.max(1, Math.ceil(Math.hypot(b.lon - a.lon, b.lat - a.lat) / 0.15));
      return Array.from({ length: n }, (_, k): LngLat => [
        a.lon + ((b.lon - a.lon) * (k + 1)) / n,
        a.lat + ((b.lat - a.lat) * (k + 1)) / n,
      ]);
    }),
  );
}

export function buildHeatGrid(corridor: Corridor, road: LngLat[]): HeatGrid {
  const { points, step_deg: step, radius_mi: radius } = corridor;
  const lons = points.map((p) => p[0]);
  const lats = points.map((p) => p[1]);
  const west = Math.min(...lons);
  const east = Math.max(...lons);
  const top = mercator(Math.max(...lats));
  const bottom = mercator(Math.min(...lats));
  const spanX = ((east - west) * Math.PI) / 180;
  const scale = LONG_SIDE_PX / Math.max(spanX, top - bottom);
  const width = Math.max(2, Math.round(spanX * scale));
  const height = Math.max(2, Math.round((top - bottom) * scale));
  const north = inverseMercator(top);
  const south = inverseMercator(bottom);

  const pixels = new Int32Array(width * height);
  const fade = new Float32Array(width * height);
  const index = new Int16Array(width * height * NEIGHBOURS);
  const weight = new Float32Array(width * height * NEIGHBOURS);
  const reach = step * 0.7;
  const kept = Math.min(NEIGHBOURS, points.length);
  // The nearest forecast points to the current pixel, closest first. Reused for speed.
  const nearIndex = new Int16Array(NEIGHBOURS);
  const nearDistance = new Float64Array(NEIGHBOURS);
  let count = 0;

  for (let y = 0; y < height; y++) {
    const lat = inverseMercator(top - ((y + 0.5) / height) * (top - bottom));
    const squeeze = Math.cos((lat * Math.PI) / 180);
    const reachable = road.filter((p) => Math.abs(p[1] - lat) * MILES_PER_DEGREE < radius);
    const roadX = Float64Array.from(reachable, (p) => p[0]);
    const roadY = Float64Array.from(reachable, (p) => p[1]);
    for (let x = 0; x < width; x++) {
      const lon = west + ((x + 0.5) / width) * (east - west);
      let nearest = Infinity;
      for (let i = 0; i < roadX.length; i++) {
        const dx = (roadX[i] - lon) * squeeze;
        const dy = roadY[i] - lat;
        const d = dx * dx + dy * dy;
        if (d < nearest) nearest = d;
      }
      const distance = Math.sqrt(nearest) * MILES_PER_DEGREE;
      if (distance >= radius) continue;

      nearDistance.fill(Infinity);
      for (let i = 0; i < lons.length; i++) {
        const dx = (lons[i] - lon) / reach;
        const dy = (lats[i] - lat) / reach;
        const d = dx * dx + dy * dy;
        if (d >= nearDistance[NEIGHBOURS - 1]) continue;
        let at = NEIGHBOURS - 1;
        for (; at > 0 && nearDistance[at - 1] > d; at--) {
          nearDistance[at] = nearDistance[at - 1];
          nearIndex[at] = nearIndex[at - 1];
        }
        nearDistance[at] = d;
        nearIndex[at] = i;
      }

      // Measured from the closest point, which keeps weights away from zero where points are far.
      let sum = 0;
      for (let k = 0; k < kept; k++) sum += Math.exp(nearDistance[0] - nearDistance[k]);
      for (let k = 0; k < kept; k++) {
        index[count * NEIGHBOURS + k] = nearIndex[k];
        weight[count * NEIGHBOURS + k] = Math.exp(nearDistance[0] - nearDistance[k]) / sum;
      }
      pixels[count] = y * width + x;
      fade[count] = Math.min(1, (radius - distance) / (radius * 0.3));
      count++;
    }
  }
  return {
    width,
    height,
    corners: [[west, north], [east, north], [east, south], [west, south]],
    pixels: pixels.slice(0, count),
    fade: fade.slice(0, count),
    index: index.slice(0, count * NEIGHBOURS),
    weight: weight.slice(0, count * NEIGHBOURS),
  };
}
