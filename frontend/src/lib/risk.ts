import { perHour } from "./format";
import type { Checkpoint, Level } from "../types";

export const LEVELS: { name: string; color: string; ink: string }[] = [
  { name: "Low", color: "#3f8f6b", ink: "#ffffff" },
  { name: "Moderate", color: "#e3b01c", ink: "#1c2723" },
  { name: "High", color: "#dd6b1f", ink: "#1c2723" },
  { name: "Severe", color: "#b8232f", ink: "#ffffff" },
  { name: "No Travel", color: "#43142f", ink: "#ffffff" },
];

export const levelName = (level: Level) => LEVELS[level].name;

export function causeText(c: Checkpoint): string {
  if (c.cause === "none") return "Clear of all limits";
  const value = {
    wind: `Wind ${c.wind_mph.toFixed(1)} mph`,
    rain: `Rain ${perHour(c.rain_in_hr)}`,
    snow: `Snow ${perHour(c.snow_in_hr)}`,
  }[c.cause];
  return c.load_rule ? `${value}, raised by load weight` : value;
}
