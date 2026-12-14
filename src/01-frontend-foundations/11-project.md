# Guided Project: A Weather Dashboard in Vanilla TypeScript

## Where we are

Chapters 1–10 taught each part of frontend development separately. This project combines them: semantic HTML, responsive CSS, typed and validated data fetching, state modelled as a discriminated union, rendering, events, storage, a build and a deployment. Building it without a framework is deliberate: you will feel exactly which parts are tedious, and Book 02 shows how React and Next.js solve them.

Ideas this chapter uses:

- **Discriminated union for request state**: `idle`, `loading`, `success`, `error` (Chapter 9).
- **Runtime validation with Zod**: checking API data before trusting its types (Chapter 9).
- **State → render**: keeping data in one place and rebuilding the view from it (Chapter 7).

This chapter combines everything in Book 01 into one small, complete, deployable project — without a framework. Doing this once makes you understand what frameworks give you.

## What we build

A weather dashboard where the user can:

1. Search for a city (with debounced suggestions).
2. See current weather and a 5-day forecast.
3. Save favorite cities (persisted in localStorage).
4. Use it on phone and desktop, with keyboard only, and offline (last data cached).

We use the free **Open-Meteo** API (no API key needed): geocoding at `https://geocoding-api.open-meteo.com/v1/search?name=...` and forecast at `https://api.open-meteo.com/v1/forecast?...`.

## Step 1: Create the project

```bash
npm create vite@latest weather -- --template vanilla-ts
cd weather
npm install
npm install zod
npm run dev
```

Folder plan:

```text
src/
├── main.ts          # wiring: events → state → render
├── api.ts           # fetch + validation (Zod)
├── state.ts         # app state and persistence
├── render.ts        # DOM rendering
├── utils.ts         # debounce, formatting
└── style.css
index.html
```

Separating **data fetching**, **state**, and **rendering** is the same architecture you will use in React apps and in frontend system design.

## Step 2: Semantic, accessible HTML

```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Weather Dashboard</title>
  <link rel="stylesheet" href="/src/style.css">
  <script type="module" src="/src/main.ts"></script>
</head>
<body>
  <header class="top">
    <h1>Weather</h1>
  </header>
  <main class="layout">
    <section aria-labelledby="search-heading" class="panel">
      <h2 id="search-heading">Find a city</h2>
      <form id="search-form" role="search">
        <label for="city">City name</label>
        <input id="city" name="city" type="search" autocomplete="off"
               aria-controls="suggestions" aria-autocomplete="list">
        <ul id="suggestions" role="listbox" aria-label="Suggestions"></ul>
      </form>
      <h2>Favorites</h2>
      <ul id="favorites" class="chips"></ul>
    </section>
    <section aria-live="polite" aria-busy="false" id="weather" class="panel"></section>
  </main>
</body>
</html>
```

`aria-live="polite"` makes screen readers announce new weather when it loads. `aria-busy` tells them while loading.

## Step 3: Validated API layer

```typescript
// src/api.ts
import { z } from "zod";

const GeoResult = z.object({
  id: z.number(),
  name: z.string(),
  country: z.string().optional(),
  latitude: z.number(),
  longitude: z.number(),
});
export type City = z.infer<typeof GeoResult>;

const GeoResponse = z.object({ results: z.array(GeoResult).optional() });

const Forecast = z.object({
  current: z.object({ temperature_2m: z.number(), weather_code: z.number(), wind_speed_10m: z.number() }),
  daily: z.object({
    time: z.array(z.string()),
    temperature_2m_max: z.array(z.number()),
    temperature_2m_min: z.array(z.number()),
    weather_code: z.array(z.number()),
  }),
});
export type Forecast = z.infer<typeof Forecast>;

async function getJson(url: string, signal?: AbortSignal): Promise<unknown> {
  const res = await fetch(url, { signal });
  if (!res.ok) throw new Error(`Request failed: HTTP ${res.status}`);
  return res.json();
}

export async function searchCities(query: string, signal?: AbortSignal): Promise<City[]> {
  const url = new URL("https://geocoding-api.open-meteo.com/v1/search");
  url.searchParams.set("name", query);
  url.searchParams.set("count", "5");
  const data = GeoResponse.parse(await getJson(url.toString(), signal));
  return data.results ?? [];
}

export async function getForecast(city: City, signal?: AbortSignal): Promise<Forecast> {
  const url = new URL("https://api.open-meteo.com/v1/forecast");
  url.searchParams.set("latitude", String(city.latitude));
  url.searchParams.set("longitude", String(city.longitude));
  url.searchParams.set("current", "temperature_2m,weather_code,wind_speed_10m");
  url.searchParams.set("daily", "temperature_2m_max,temperature_2m_min,weather_code");
  url.searchParams.set("timezone", "auto");
  return Forecast.parse(await getJson(url.toString(), signal));
}
```

## Step 4: State with a discriminated union and persistence

```typescript
// src/state.ts
import type { City, Forecast } from "./api";

export type WeatherState =
  | { status: "empty" }
  | { status: "loading"; city: City }
  | { status: "ready"; city: City; forecast: Forecast; fromCache: boolean }
  | { status: "error"; city: City; message: string };

export type AppState = {
  suggestions: City[];
  favorites: City[];
  weather: WeatherState;
};

const FAV_KEY = "weather:favorites";
const CACHE_KEY = (id: number) => `weather:forecast:${id}`;

export function loadFavorites(): City[] {
  try { return JSON.parse(localStorage.getItem(FAV_KEY) ?? "[]"); }
  catch { return []; }
}
export function saveFavorites(cities: City[]) {
  localStorage.setItem(FAV_KEY, JSON.stringify(cities));
}
export function cacheForecast(city: City, f: Forecast) {
  localStorage.setItem(CACHE_KEY(city.id), JSON.stringify(f));
}
export function cachedForecast(city: City): Forecast | null {
  const raw = localStorage.getItem(CACHE_KEY(city.id));
  return raw ? JSON.parse(raw) : null;
}

let state: AppState = { suggestions: [], favorites: loadFavorites(), weather: { status: "empty" } };
const listeners = new Set<(s: AppState) => void>();

export const getState = () => state;
export function setState(patch: Partial<AppState>) {
  state = { ...state, ...patch };
  listeners.forEach(fn => fn(state));
}
export function subscribe(fn: (s: AppState) => void) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
```

This tiny "store" (state + setState + subscribe) is the same pattern used by state libraries like Zustand and Redux.

!!! challenge "Checkpoint: a working data layer"
    Before building the UI, call your validated API function from the console for two cities, one valid and one misspelled. You are ready to continue if the valid city returns typed data, the invalid one produces a clear error state rather than an exception, and a corrupted response (edit the JSON in a test) fails validation.

## Step 5: Rendering

```typescript
// src/render.ts
import type { AppState } from "./state";

const WMO: Record<number, string> = { 0: "Clear", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
  45: "Fog", 61: "Rain", 63: "Rain", 65: "Heavy rain", 71: "Snow", 80: "Showers", 95: "Thunderstorm" };
const describe = (code: number) => WMO[code] ?? "—";

const dayFmt = new Intl.DateTimeFormat(undefined, { weekday: "short", day: "numeric" });

export function render(s: AppState) {
  // Suggestions
  const sug = document.querySelector<HTMLUListElement>("#suggestions")!;
  sug.replaceChildren(...s.suggestions.map(c => {
    const li = document.createElement("li");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.dataset.id = String(c.id);
    btn.textContent = `${c.name}${c.country ? ", " + c.country : ""}`;
    li.append(btn);
    return li;
  }));

  // Favorites
  const fav = document.querySelector<HTMLUListElement>("#favorites")!;
  fav.replaceChildren(...s.favorites.map(c => {
    const li = document.createElement("li");
    li.innerHTML = `<button type="button" class="chip" data-fav="${c.id}"></button>`;
    li.querySelector("button")!.textContent = c.name;
    return li;
  }));

  // Weather panel
  const panel = document.querySelector<HTMLElement>("#weather")!;
  const w = s.weather;
  panel.setAttribute("aria-busy", String(w.status === "loading"));

  if (w.status === "empty") {
    panel.innerHTML = `<p class="muted">Search for a city to see the weather.</p>`;
  } else if (w.status === "loading") {
    panel.innerHTML = `<p>Loading weather for <strong></strong>…</p>`;
    panel.querySelector("strong")!.textContent = w.city.name;
  } else if (w.status === "error") {
    panel.innerHTML = `<p role="alert">Could not load weather: <span></span></p>
                       <button type="button" id="retry">Try again</button>`;
    panel.querySelector("span")!.textContent = w.message;
  } else {
    const { current, daily } = w.forecast;
    const isFav = s.favorites.some(f => f.id === w.city.id);
    panel.innerHTML = `
      <div class="current">
        <h2></h2>
        <p class="temp">${Math.round(current.temperature_2m)}°C</p>
        <p>${describe(current.weather_code)} · wind ${current.wind_speed_10m} km/h</p>
        ${w.fromCache ? `<p class="muted">Showing saved data (offline)</p>` : ""}
        <button type="button" id="toggle-fav" aria-pressed="${isFav}">
          ${isFav ? "★ Saved" : "☆ Save"}</button>
      </div>
      <ol class="days">
        ${daily.time.slice(0, 5).map((t, i) => `
          <li><span>${dayFmt.format(new Date(t))}</span>
              <span>${describe(daily.weather_code[i]!)}</span>
              <span>${Math.round(daily.temperature_2m_min[i]!)}° / ${Math.round(daily.temperature_2m_max[i]!)}°</span></li>`).join("")}
      </ol>`;
    panel.querySelector("h2")!.textContent = w.city.name;
  }
}
```

Note how every piece of **user- or API-provided text** is set with `textContent`, never interpolated into `innerHTML`. Only numbers and our own fixed strings go into HTML templates.

## Step 6: Wiring events

```typescript
// src/main.ts
import "./style.css";
import { searchCities, getForecast, type City } from "./api";
import { getState, setState, subscribe, saveFavorites, cacheForecast, cachedForecast } from "./state";
import { render } from "./render";
import { debounce } from "./utils";

subscribe(render);
render(getState());

let searchCtrl: AbortController | undefined;
const runSearch = debounce(async (q: string) => {
  searchCtrl?.abort();
  if (q.length < 2) return setState({ suggestions: [] });
  searchCtrl = new AbortController();
  try {
    setState({ suggestions: await searchCities(q, searchCtrl.signal) });
  } catch (e) {
    if ((e as Error).name !== "AbortError") setState({ suggestions: [] });
  }
}, 300);

document.querySelector<HTMLInputElement>("#city")!
  .addEventListener("input", (e) => runSearch((e.target as HTMLInputElement).value.trim()));

let weatherCtrl: AbortController | undefined;
async function showCity(city: City) {
  weatherCtrl?.abort();
  weatherCtrl = new AbortController();
  setState({ suggestions: [], weather: { status: "loading", city } });
  try {
    const forecast = await getForecast(city, weatherCtrl.signal);
    cacheForecast(city, forecast);
    setState({ weather: { status: "ready", city, forecast, fromCache: false } });
    history.replaceState(null, "", `?city=${city.id}`);
  } catch (e) {
    if ((e as Error).name === "AbortError") return;
    const cached = cachedForecast(city);
    setState({ weather: cached
      ? { status: "ready", city, forecast: cached, fromCache: true }
      : { status: "error", city, message: (e as Error).message } });
  }
}

document.addEventListener("click", (e) => {
  const t = e.target as HTMLElement;
  const s = getState();
  const sugBtn = t.closest<HTMLButtonElement>("#suggestions button");
  if (sugBtn) {
    const city = s.suggestions.find(c => String(c.id) === sugBtn.dataset.id);
    if (city) showCity(city);
  }
  const favBtn = t.closest<HTMLButtonElement>("[data-fav]");
  if (favBtn) {
    const city = s.favorites.find(c => String(c.id) === favBtn.dataset.fav);
    if (city) showCity(city);
  }
  if (t.closest("#toggle-fav") && s.weather.status === "ready") {
    const city = s.weather.city;
    const exists = s.favorites.some(f => f.id === city.id);
    const favorites = exists ? s.favorites.filter(f => f.id !== city.id) : [...s.favorites, city];
    saveFavorites(favorites);
    setState({ favorites });
  }
  if (t.closest("#retry") && s.weather.status === "error") showCity(s.weather.city);
});

document.querySelector("#search-form")!.addEventListener("submit", (e) => {
  e.preventDefault();
  const first = getState().suggestions[0];
  if (first) showCity(first);
});
```

```typescript
// src/utils.ts
export function debounce<A extends unknown[]>(fn: (...args: A) => void, ms: number) {
  let t: ReturnType<typeof setTimeout> | undefined;
  return (...args: A) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}
```

## Step 7: Responsive CSS

```css
:root { --brand: oklch(0.55 0.2 264); --bg: #f6f7fb; --card: #fff; --text: #1d1d1f; --muted: #6b7280; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #0f1115; --card: #181b22; --text: #e8e8ea; --muted: #9aa0aa; }
}
*, *::before, *::after { box-sizing: border-box; }
body { margin: 0; font-family: system-ui, sans-serif; background: var(--bg); color: var(--text); }
.top { padding: 1rem 1.5rem; }
.layout { display: grid; gap: 1rem; padding: 0 1rem 2rem;
          grid-template-columns: 1fr; max-width: 1100px; margin-inline: auto; }
@media (min-width: 800px) { .layout { grid-template-columns: 320px 1fr; } }
.panel { background: var(--card); border-radius: 12px; padding: 1rem 1.25rem; }
input { width: 100%; padding: .6rem .75rem; font: inherit; border-radius: 8px; border: 1px solid #ccd; }
#suggestions button, .chip { font: inherit; padding: .4rem .7rem; border-radius: 8px;
  border: 1px solid #ccd; background: transparent; color: inherit; cursor: pointer; min-height: 44px; }
.chips { display: flex; flex-wrap: wrap; gap: .5rem; list-style: none; padding: 0; }
.temp { font-size: clamp(2.5rem, 2rem + 3vw, 4rem); margin: .25rem 0; }
.days { list-style: none; padding: 0; display: grid; gap: .5rem; }
.days li { display: grid; grid-template-columns: 6rem 1fr auto; gap: .5rem;
           padding: .5rem 0; border-top: 1px solid color-mix(in oklch, var(--muted) 30%, transparent); }
.muted { color: var(--muted); }
:focus-visible { outline: 3px solid var(--brand); outline-offset: 2px; }
```

## Step 8: Build and deploy

```bash
npm run build      # outputs dist/
```

`dist/` is a **static site**: just HTML, JS and CSS files. Deploy it free on Netlify, Vercel, Cloudflare Pages or GitHub Pages (drag-and-drop `dist/` or connect the Git repo). Book 08 also shows how to serve it with Nginx on your own VPS.

## Step 9: Check quality

- Run **Lighthouse**: aim for 90+ in Performance, Accessibility, Best Practices.
- Navigate with **keyboard only**.
- Test with **network offline** after one successful load.
- Test on a **real phone**.

## What you learned — and what was painful

You built a real app with clean layers, validated data, accessible markup, race-condition-safe requests, persistence, offline fallback, and responsive design.

You also felt the pain points that frameworks solve:

- Manually re-rendering whole sections, losing input focus inside re-rendered areas.
- Building HTML strings and remembering to escape user text.
- Wiring global click handlers.

Book 02 starts exactly here: React and modern frameworks.

!!! exercise "Extend the project"
    1. Add keyboard navigation (Arrow Up/Down, Enter) for the suggestions listbox.
    2. Add a °C/°F toggle stored in localStorage.
    3. Read `?city=` from the URL on load so links are shareable.
    4. Add a service worker so the app shell loads offline.
    5. Write unit tests for `debounce` and the forecast parsing with Vitest.

## What comes next

Book 01 is complete: you can build and deploy a small typed web application without a framework. You also felt the pain points: manually re-rendering on every state change, keeping the DOM in sync, and organising growing code. Book 02 introduces React and Next.js, which solve exactly those problems.

!!! summary "Book 01 summary"
    You now know how to structure content with semantic, accessible HTML; style and lay it out with modern CSS; program the browser with JavaScript, including closures and the event loop; manipulate the DOM safely; use browser storage and real-time APIs; write type-safe code with TypeScript and validated data; and use professional tooling. Next: **Book 02 — Modern Frontend Engineering.**

!!! quiz "Quiz"
    1. The weather API is down. Which state should the UI show, what should the user be able to do, and how does the discriminated union guarantee you handle it?
    2. Favourite cities are saved in `localStorage`. A new release changes the stored format from an array of names to an array of objects. What breaks, and how do you handle old data safely?
    3. The page re-renders the whole forecast list on every keystroke in the search box. What two problems can this cause, and what would you change?
    4. Why validate the API response with Zod even though the API is from a reputable provider?
    5. You deploy to a static host. Which files are deployed, which can be cached for a year, and which must be revalidated on every visit?
