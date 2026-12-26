import { useRef } from "react";

/** Says where the numbers come from and what they leave out. */
export function About() {
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <button type="button" className="link" onClick={() => dialog.current?.showModal()}>
        About this data
      </button>
      <dialog ref={dialog} className="about" aria-labelledby="about-title">
        <h2 id="about-title">About this data</h2>
        <p>
          Each checkpoint uses the hourly forecast for the time the truck is due there. The worst of wind, rain and snow
          sets its risk level, and the load weight can raise a wind level.
        </p>
        <ul>
          <li>Wind levels use sustained wind. Gusts are listed for information and do not change a level.</li>
          <li>Arrival times cover driving only. Fuel stops and required rest breaks are not included.</li>
          <li>Truck speed is limited to 65 mph. Live traffic and road closures are not included.</li>
          <li>Trips over about 930 miles use car routing, so check bridge heights and truck restrictions.</li>
        </ul>
        <p>
          Routes: Valhalla and OSRM, on OpenStreetMap data. Weather: Open-Meteo. Place search: Photon. This is a planning
          aid. Drivers should follow official warnings and closures.
        </p>
        <form method="dialog">
          <button className="secondary">Close</button>
        </form>
      </dialog>
    </>
  );
}
