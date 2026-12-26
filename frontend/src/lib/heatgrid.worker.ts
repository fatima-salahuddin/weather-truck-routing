import type { Corridor, LngLat } from "../types";
import { buildHeatGrid } from "./heatgrid";

self.onmessage = (event: MessageEvent<{ corridor: Corridor; road: LngLat[] }>) => {
  const grid = buildHeatGrid(event.data.corridor, event.data.road);
  // Hand the arrays over instead of copying them.
  self.postMessage(grid, {
    transfer: [grid.pixels.buffer, grid.fade.buffer, grid.index.buffer, grid.weight.buffer],
  });
};
