/**
 * Paints the corridor heatmap onto a small canvas that the map stretches over the trip.
 *
 * heatgrid.ts has already worked out which forecast points affect each pixel. Moving the slider
 * only mixes numbers and looks up colours, which takes a few milliseconds and needs no network.
 */
import type { Condition, Corridor, HeatLayer, Heatmap, Route } from "../types";
import { buildHeatGrid, NEIGHBOURS, roadPoints, type HeatGrid } from "./heatgrid";
import { LEVELS } from "./risk";

const CONDITIONS: Condition[] = ["wind", "rain", "snow"];

/** Colour table for shades 0-450. Opacity rises with risk so calm weather leaves the map readable. */
export const PALETTE = (() => {
  const alpha = [0.16, 0.5, 0.62, 0.7, 0.78];
  const table = new Uint8ClampedArray(451 * 4);
  const rgb = LEVELS.map(({ color }) => [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)));
  for (let s = 0; s <= 450; s++) {
    // Fade from one level's colour to the next only within 0.15 of the limit between them:
    // edges look soft, while most of each band keeps the exact legend colour.
    const edge = Math.min(4, Math.max(1, Math.round(s / 100)));
    const mix = Math.min(1, Math.max(0, (s / 100 - edge + 0.15) / 0.3));
    for (let c = 0; c < 3; c++) table[s * 4 + c] = rgb[edge - 1][c] + (rgb[edge][c] - rgb[edge - 1][c]) * mix;
    table[s * 4 + 3] = 255 * (alpha[edge - 1] + (alpha[edge] - alpha[edge - 1]) * mix);
  }
  return table;
})();

export class HeatField {
  readonly canvas = document.createElement("canvas");
  private readonly image: ImageData;
  private readonly context: CanvasRenderingContext2D;

  constructor(readonly grid: HeatGrid, private readonly heat: Heatmap) {
    this.canvas.width = grid.width;
    this.canvas.height = grid.height;
    this.context = this.canvas.getContext("2d")!;
    this.image = this.context.createImageData(grid.width, grid.height);
  }

  /** Shade (level x 100) at every forecast point for a possibly fractional hour. */
  private shadesAt(hour: number, layer: HeatLayer): Float32Array {
    const before = Math.min(this.heat.hours, Math.floor(hour));
    const after = Math.min(this.heat.hours, before + 1);
    const t = hour - before;
    const used = layer === "all" ? CONDITIONS : [layer];
    const out = new Float32Array(this.heat.layers.wind.length);
    for (const name of used) {
      this.heat.layers[name].forEach((series, i) => {
        out[i] = Math.max(out[i], series[before] + (series[after] - series[before]) * t);
      });
    }
    return out;
  }

  draw(hour: number, layer: HeatLayer): void {
    const shades = this.shadesAt(hour, layer);
    const { data } = this.image;
    const { pixels, fade, index, weight } = this.grid;
    for (let p = 0; p < pixels.length; p++) {
      let shade = 0;
      for (let k = p * NEIGHBOURS; k < (p + 1) * NEIGHBOURS; k++) shade += shades[index[k]] * weight[k];
      const from = Math.min(450, Math.round(shade)) * 4;
      const to = pixels[p] * 4;
      data[to] = PALETTE[from];
      data[to + 1] = PALETTE[from + 1];
      data[to + 2] = PALETTE[from + 2];
      data[to + 3] = PALETTE[from + 3] * fade[p];
    }
    this.context.putImageData(this.image, 0, 0);
  }
}

/** Builds the grid in a worker, so the map stays responsive. Returns a function that cancels it. */
export function requestHeatGrid(corridor: Corridor, routes: Route[], onReady: (grid: HeatGrid) => void): () => void {
  const road = roadPoints(routes);
  const worker = new Worker(new URL("./heatgrid.worker.ts", import.meta.url), { type: "module" });
  worker.onmessage = (event: MessageEvent<HeatGrid>) => {
    worker.terminate();
    onReady(event.data);
  };
  worker.onerror = () => {
    // The worker file could not load. A short pause is better than no heatmap.
    worker.terminate();
    onReady(buildHeatGrid(corridor, road));
  };
  worker.postMessage({ corridor, road });
  return () => worker.terminate();
}
