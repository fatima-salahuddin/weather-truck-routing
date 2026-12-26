import {
  AttributionControl,
  LngLatBounds,
  Map as MapLibre,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
  type CanvasSource,
  type GeoJSONSource,
} from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { memo, useEffect, useMemo, useRef, useState } from "react";
import { clock, perHour } from "../lib/format";
import { HeatField, requestHeatGrid } from "../lib/heatfield";
import { causeText, LEVELS, levelName } from "../lib/risk";
import { truckLocator } from "../lib/truck";
import type { Checkpoint, HeatLayer, Heatmap, Plan } from "../types";

setWorkerUrl(workerUrl);

const STYLE_URL = "https://tiles.openfreemap.org/styles/positron";
const riskColor: any = ["match", ["get", "level"], ...LEVELS.flatMap((l, i) => [i, l.color]), "#000"];
const EMPTY = { type: "FeatureCollection" as const, features: [] };

interface Props {
  plan: Plan | null;
  heatmap: Heatmap | null;
  selectedId: string | null;
  activeStop: number | null;
  hour: number;
  layer: HeatLayer;
  onSelectRoute: (id: string) => void;
  onSelectStop: (routeId: string, index: number) => void;
}

export const RouteMap = memo(function RouteMap(props: Props) {
  const { plan, heatmap, selectedId, activeStop, hour, layer } = props;
  const holder = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<MapLibre | null>(null);
  const [failed, setFailed] = useState(false);
  const handlers = useRef(props);
  handlers.current = props;

  // Create the map once.
  useEffect(() => {
    let instance: MapLibre;
    try {
      instance = new MapLibre({
        container: holder.current!,
        style: STYLE_URL,
        bounds: [[-124, 25], [-67, 49]],
        attributionControl: false,
        dragRotate: false,
        pitchWithRotate: false,
      });
    } catch {
      setFailed(true); // no WebGL
      return;
    }
    instance.touchZoomRotate.disableRotation();
    instance.addControl(new NavigationControl({ showCompass: false }), "top-right");
    instance.addControl(new AttributionControl({ compact: true, customAttribution: "Weather: Open-Meteo" }), "top-left");
    instance.on("load", () => {
      addLayers(instance);
      warmUp(instance);
      setMap(instance);
    });
    instance.on("click", "stops", (e) => {
      const p = e.features![0].properties;
      handlers.current.onSelectStop(p.route, p.index);
    });
    instance.on("click", "routes-hit", (e) => {
      if (instance.queryRenderedFeatures(e.point, { layers: ["stops"] }).length) return;
      handlers.current.onSelectRoute(e.features![0].properties.route);
    });
    for (const id of ["stops", "routes-hit"]) {
      instance.on("mouseenter", id, () => (instance.getCanvas().style.cursor = "pointer"));
      instance.on("mouseleave", id, () => (instance.getCanvas().style.cursor = ""));
    }
    return () => instance.remove();
  }, []);

  // Routes, checkpoints, end markers.
  useEffect(() => {
    if (!map || !plan) return;
    (map.getSource("routes") as GeoJSONSource).setData({
      type: "FeatureCollection",
      features: plan.routes.flatMap((r) =>
        r.segments.map((s) => ({
          type: "Feature" as const,
          properties: { route: r.id, level: s.level },
          geometry: { type: "LineString" as const, coordinates: s.coordinates },
        })),
      ),
    });
    (map.getSource("stops") as GeoJSONSource).setData({
      type: "FeatureCollection",
      features: plan.routes.flatMap((r) =>
        r.checkpoints.map((c, index) => ({
          type: "Feature" as const,
          properties: { route: r.id, index, level: c.level },
          geometry: { type: "Point" as const, coordinates: [c.lon, c.lat] },
        })),
      ),
    });
    const bounds = new LngLatBounds();
    plan.routes.forEach((r) => r.segments.forEach((s) => s.coordinates.forEach((c) => bounds.extend(c))));
    map.fitBounds(bounds, { padding: fitPadding(map), duration: reducedMotion() ? 0 : 900 });

    const stops = plan.routes[0].checkpoints;
    const ends = [stops[0], stops[stops.length - 1]].map((c, i) =>
      new Marker({ element: badge("end", i ? "End" : "Start"), anchor: "bottom", offset: [0, -18] })
        .setLngLat([c.lon, c.lat])
        .addTo(map),
    );
    return () => ends.forEach((m) => m.remove());
  }, [map, plan]);

  // Which route stands out.
  useEffect(() => {
    if (!map || !plan || !selectedId) return;
    const chosen: any = ["==", ["get", "route"], selectedId];
    map.setFilter("routes-main", chosen);
    map.setFilter("routes-main-edge", chosen);
    map.setFilter("routes-other", ["!=", ["get", "route"], selectedId]);
    for (const [name, value] of Object.entries(stopPaint(chosen))) map.setPaintProperty("stops", name as any, value);
    map.setLayoutProperty("stops", "circle-sort-key", ["case", chosen, 1, 0]);

    const labels = plan.routes.map((r) => {
      const element = badge(r.id === selectedId ? "sign sign-on" : "sign", r.id, `Select Route ${r.id}`);
      element.addEventListener("click", (e) => {
        e.stopPropagation();
        handlers.current.onSelectRoute(r.id);
      });
      return new Marker({ element }).setLngLat(r.label_at).addTo(map);
    });
    return () => labels.forEach((m) => m.remove());
  }, [map, plan, selectedId]);

  // Details for the chosen checkpoint.
  useEffect(() => {
    const stop = plan?.routes.find((r) => r.id === selectedId)?.checkpoints[activeStop ?? -1];
    if (!map || !stop) return;
    const popup = new Popup({ closeButton: false, closeOnClick: true, offset: 12, maxWidth: "260px" })
      .setLngLat([stop.lon, stop.lat])
      .setDOMContent(stopDetails(stop))
      .addTo(map);
    if (!map.getBounds().contains([stop.lon, stop.lat])) map.panTo([stop.lon, stop.lat]);
    return () => {
      popup.remove();
    };
  }, [map, plan, selectedId, activeStop]);

  // Heatmap: prepare once per forecast, in the background, then only repaint.
  const [field, setField] = useState<HeatField | null>(null);
  useEffect(() => {
    if (!plan || !heatmap) return;
    const cancel = requestHeatGrid(plan.corridor, plan.routes, (grid) => setField(new HeatField(grid, heatmap)));
    return () => {
      cancel();
      setField(null);
    };
  }, [plan, heatmap]);
  useEffect(() => {
    if (!map || !field) return;
    map.addSource("heat", { type: "canvas", canvas: field.canvas, coordinates: field.grid.corners, animate: false });
    map.addLayer({ id: "heat", type: "raster", source: "heat", paint: { "raster-fade-duration": 0 } }, "routes-other");
    return () => {
      if (!map.style) return; // the map itself is already gone
      map.removeLayer("heat");
      map.removeSource("heat");
    };
  }, [map, field]);
  useEffect(() => {
    if (!map || !field) return;
    field.draw(hour, layer);
    const source = map.getSource("heat") as CanvasSource | undefined;
    source?.play(); // upload this one frame
    source?.pause();
  }, [map, field, hour, layer]);

  // The truck's own position at the slider's hour.
  const locate = useMemo(() => {
    const route = plan?.routes.find((r) => r.id === selectedId);
    return route ? truckLocator(route) : null;
  }, [plan, selectedId]);
  const truck = useRef<Marker | null>(null);
  useEffect(() => {
    if (!map || !locate) return;
    truck.current = new Marker({ element: truckIcon() }).setLngLat(locate(handlers.current.hour)).addTo(map);
    return () => {
      truck.current?.remove();
    };
  }, [map, locate]);
  useEffect(() => {
    if (locate) truck.current?.setLngLat(locate(hour));
  }, [locate, hour]);

  return (
    <div className="map-wrap">
      <div ref={holder} className="map" role="region" aria-label="Map of routes, checkpoints and weather" />
      {failed && <p className="map-note">This browser cannot draw the map because WebGL is off. Routes and checkpoints are still listed.</p>}
      {!plan && !failed && <p className="map-note">Enter a trip to see three routes and the weather on each one.</p>}
    </div>
  );
});

const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function fitPadding(map: MapLibre) {
  const { clientWidth, clientHeight } = map.getContainer();
  const side = Math.min(60, clientWidth * 0.1);
  return { top: Math.min(70, clientHeight * 0.18), bottom: Math.min(190, clientHeight * 0.2), left: side, right: side };
}

/** Checkpoints on the chosen route are larger and stronger. */
const stopPaint = (chosen: any): Record<string, any> => ({
  "circle-radius": [
    "interpolate", ["linear"], ["zoom"],
    4, ["case", chosen, 3, 1.5],
    7, ["case", chosen, 5.5, 3.5],
    10, ["case", chosen, 8, 5],
  ],
  "circle-opacity": ["case", chosen, 1, 0.75],
  "circle-stroke-width": ["case", chosen, 1.5, 0.75],
});

function addLayers(map: MapLibre) {
  map.addSource("routes", { type: "geojson", data: EMPTY });
  map.addSource("stops", { type: "geojson", data: EMPTY });
  const round = { "line-cap": "round" as const, "line-join": "round" as const };
  map.addLayer({
    id: "routes-other", type: "line", source: "routes", layout: round,
    paint: { "line-color": riskColor, "line-width": 3, "line-opacity": 0.65 },
  });
  map.addLayer({
    id: "routes-main-edge", type: "line", source: "routes", layout: round, filter: ["==", "route", ""],
    paint: { "line-color": "#1c2723", "line-width": 8.5 },
  });
  map.addLayer({
    id: "routes-main", type: "line", source: "routes", layout: round, filter: ["==", "route", ""],
    paint: { "line-color": riskColor, "line-width": 5.5 },
  });
  // Invisible and wide, so thin lines are easy to click or tap.
  map.addLayer({
    id: "routes-hit", type: "line", source: "routes", paint: { "line-color": "#000", "line-width": 18, "line-opacity": 0 },
  });
  map.addLayer({
    id: "stops", type: "circle", source: "stops",
    paint: { "circle-color": riskColor, "circle-radius": 3, "circle-stroke-color": "#fdfcf8", "circle-stroke-width": 1 },
  });
}

/**
 * Draws one transparent image, line and dot while the map starts. The browser prepares its
 * drawing code for each kind on first use, and together that froze the first trip for up to
 * half a second. The paint settings must be the same kinds as the real layers' to count.
 */
function warmUp(map: MapLibre) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 2;
  canvas.getContext("2d");
  map.addSource("warm-image", {
    type: "canvas", canvas, animate: false, coordinates: [[-124, 49], [-67, 49], [-67, 25], [-124, 25]],
  });
  const properties = { level: 0, route: "" };
  map.addSource("warm-shapes", {
    type: "geojson",
    data: {
      type: "FeatureCollection",
      features: [
        { type: "Feature", properties, geometry: { type: "LineString", coordinates: [[-100, 40], [-95, 40]] } },
        { type: "Feature", properties, geometry: { type: "Point", coordinates: [-100, 40] } },
      ],
    },
  });
  const clear = "rgba(0, 0, 0, 0)";
  const clearByLevel: any = ["match", ["get", "level"], 0, clear, "#000"];
  map.addLayer({ id: "warm-image", type: "raster", source: "warm-image", paint: { "raster-fade-duration": 0 } });
  map.addLayer({
    id: "warm-line", type: "line", source: "warm-shapes", paint: { "line-color": clearByLevel, "line-width": 3, "line-opacity": 0.65 },
  });
  map.addLayer({
    id: "warm-dot", type: "circle", source: "warm-shapes", filter: ["==", ["geometry-type"], "Point"],
    paint: { "circle-color": clearByLevel, "circle-stroke-color": clear, ...stopPaint(["==", ["get", "route"], ""]) },
  });
  map.once("idle", () => {
    for (const id of ["warm-image", "warm-line", "warm-dot"]) map.removeLayer(id);
    for (const id of ["warm-image", "warm-shapes"]) map.removeSource(id);
  });
}

function badge(className: string, text: string, label?: string): HTMLElement {
  const element = document.createElement(label ? "button" : "div");
  element.className = className;
  element.innerHTML = "<span></span>";
  element.firstElementChild!.textContent = text;
  if (label) element.setAttribute("aria-label", label);
  return element;
}

function truckIcon(): HTMLElement {
  const element = document.createElement("div");
  element.className = "truck";
  element.title = "Truck position at the slider time";
  element.innerHTML =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 6h12v10H2zM15 9h4l3 4v3h-7z"/><circle cx="7" cy="18" r="2"/><circle cx="18" cy="18" r="2"/></svg>';
  return element;
}

function stopDetails(stop: Checkpoint): HTMLElement {
  const box = document.createElement("div");
  box.className = "stop-card";
  const line = (tag: string, text: string) => {
    const el = document.createElement(tag);
    el.textContent = text;
    box.append(el);
    return el;
  };
  const tag = line("span", levelName(stop.level));
  tag.className = "tag";
  tag.style.background = LEVELS[stop.level].color;
  tag.style.color = LEVELS[stop.level].ink;
  line("strong", `Mile ${Math.round(stop.mile)}, ${clock(stop.eta, stop.time_zone)}`);
  line("p", causeText(stop));
  const gust = stop.gust_mph === null ? "" : `, gusts ${Math.round(stop.gust_mph)}`;
  line("p", `Wind ${stop.wind_mph.toFixed(1)} mph${gust}. Rain ${perHour(stop.rain_in_hr)}, snow ${perHour(stop.snow_in_hr)}.`);
  return box;
}
