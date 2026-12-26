# Weather-aware truck routing

A React and Django app that compares three truck routes by the weather the truck will meet on each one, then recommends one.

**Live app:** https://weather-truck-routing-mu.vercel.app

Enter an origin, destination, departure time and load weight. The app finds three routes, works out when the truck reaches each checkpoint, reads the forecast for that place and hour, applies the wind, rain, snow and load rules, and ranks the routes. A 48-hour slider plays the forecast along the corridor.

## Run it

Python 3.12+ and Node 20.19+. No API keys or database are needed.

```bash
# Backend, http://localhost:8000
cd backend
python -m venv .venv
.venv/Scripts/activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver

# Frontend with live reload, http://localhost:5173 (second terminal)
cd frontend
npm install
npm run dev
```

After `npm run build`, Django serves the whole app from port 8000. Restart Django after each build.

Tests: `python manage.py test` in `backend`, and `npm test` in `frontend`.

### Hosting

On Vercel, import the repository. `vercel.json` builds the frontend and runs Django under `/api`, and no settings are needed.

Anywhere else, use Docker: the `Dockerfile` builds the frontend and serves everything from one container, on `$PORT`.

| Variable | Purpose |
| --- | --- |
| `DJANGO_ALLOWED_HOSTS` | Required outside Vercel. Your domain, for example `my-app.up.railway.app`. Separate several with commas. |
| `OPEN_METEO_API_KEY` | Optional. Raises the weather request limit. |

## How it works

```
POST /api/plans                                POST /api/heatmap
  routing.py    three distinct routes            weather.py  48 h for a grid around the routes
  planner.py    checkpoints and ETAs             risk.py     same rules, as map shades
  weather.py    forecast at each ETA
  risk.py       level for each checkpoint
  recommend.py  ranking and reason
```

Routes appear first and the heatmap loads after them, so a slow forecast never delays the answer.

**Three routes.** Valhalla's truck profile gives a route and alternates. If fewer than three are clearly different, the app asks again through points on either side of the fastest route. It rejects options that share over 75% of their road with a better one, take over 1.6 times as long, or double back. If a trip has too few distinct roads, the shared limit relaxes to 93%, and the page says so if there are still fewer than three. Valhalla's public server refuses trips over about 930 miles, so those use OSRM's car profile with speeds capped at 65 mph. The page tells the user when this happens.

When two routes share the same main roads, each is also labelled with a road it uses more than the others.

**Weather at arrival time.** Wind is a reading on the hour, so it is interpolated. Rain and snow are totals for the hour that ends at each timestamp, so an arrival at 14:20 uses the 15:00 value. Forecasts are requested for the road itself, because the service adjusts for ground height. Missing data is an error and is never treated as calm weather. Readings keep the precision the service publishes, so the number shown is always the number that was judged.

**Risk.** `risk.py` holds every threshold. The worst of wind, rain and snow sets the level. Each checkpoint stands for the road halfway to its neighbours, which gives the miles at each level and a mileage-weighted average.

**Recommendation.** Fewest Severe miles, then fewest High miles, then lowest average risk, then shortest time. If the best route still has High or Severe miles, the page says "with caution" and lists them.

**Heatmap.** Each pixel's link to nearby forecast points is worked out once per trip, in a web worker, so the page does not freeze. Moving the slider only mixes numbers and looks up colours, with no network request. An update took about 3 ms in testing.

## Decisions where the brief was open

- **No Travel miles** are not in the ranking list. They are compared first, so a drivable route always beats one with a No Travel stretch. If every route has one, the app advises against the trip.
- **Miles** are compared as whole miles, but any stretch under a mile counts as one, so a short No Travel stretch is never rounded away.
- **Average risk** is compared to one decimal place. Otherwise a meaningless difference would outrank hours of driving.
- **Decimal values** fall in the band whose lower limit they have reached: 34.6 mph is Moderate. Exactly 1.00 in/hr of rain is Severe, because the brief puts No Travel above 1.00.
- **Wind** means sustained wind. Gusts are shown but do not change the level.
- **The slider** starts at departure, so hour 0 matches the start of the trip.

## Known limits

- ETAs cover driving only. Fuel stops, required rest breaks, traffic and closures are not included.
- Risk is sampled at checkpoints. Two routes on the same road can sample different spots, so 10-mile spacing is best when weather changes over short distances.
- On very long trips with dense checkpoints, nearby checkpoints share a forecast to stay within the free weather limit.
- The routing, weather and place search services are free and shared. They can be slow or limit requests, and the app says so when that happens.
- Coverage is the contiguous United States, with departures up to 12 days ahead.

## Data

Routes: [Valhalla](https://github.com/valhalla/valhalla) and [OSRM](https://project-osrm.org), on [OpenStreetMap](https://www.openstreetmap.org/copyright) data. Weather: [Open-Meteo](https://open-meteo.com). Places: [Photon](https://photon.komoot.io). Map: [OpenFreeMap](https://openfreemap.org) and [MapLibre](https://maplibre.org).

This is a planning aid. Drivers should follow official warnings and road closures.
