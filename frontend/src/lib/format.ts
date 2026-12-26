export function duration(hours: number): string {
  const minutes = Math.round(hours * 60);
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return h ? (m ? `${h} h ${m} min` : `${h} h`) : `${m} min`;
}

export const miles = (value: number) => `${Math.round(value).toLocaleString("en-US")} mi`;

/** Rain or snow rate. A third decimal appears when it matters: 0.098 must not read as 0.10. */
export const perHour = (inches: number) =>
  `${inches.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 3 })} in/hr`;

/** Clock time at a place, for example "Fri 2:15 PM CST". */
export function clock(date: Date | string, timeZone: string, withDate = false): string {
  return new Intl.DateTimeFormat("en-US", {
    weekday: "short",
    ...(withDate ? { month: "short", day: "numeric" } : {}),
    hour: "numeric",
    minute: "2-digit",
    timeZone,
    timeZoneName: "short",
  })
    .format(new Date(date))
    .replace(/, (?=\d+:)/, " ");
}

/** 8 AM tomorrow, which is still ahead in every US time zone wherever the browser is. */
export function tomorrowMorning(now = new Date()): string {
  const t = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())}T08:00`;
}
