import { useEffect, useState } from "react";
import { ApiError, fetchBuildings, fetchRoute } from "./api";
import MapView from "./MapView";
import RouteSummary from "./RouteSummary";
import SchedulePanel from "./SchedulePanel";
import type { Building, RouteResponse, Units } from "./types";

type Query = { origin: string; destination: string };

// The URL holds the current route (?from=&to=&step_free=1&units=metric), so a
// route can be bookmarked or shared and survives a page reload.
const initial = new URLSearchParams(window.location.search);
const initialQuery: Query | null =
  initial.get("from") && initial.get("to")
    ? { origin: initial.get("from")!, destination: initial.get("to")! }
    : null;

export default function App() {
  const [buildings, setBuildings] = useState<Building[]>([]);
  const [tab, setTab] = useState<"route" | "schedule">("route");
  const [units, setUnits] = useState<Units>(initial.get("units") === "metric" ? "metric" : "imperial");
  const [accessible, setAccessible] = useState(initial.get("step_free") === "1");

  // Form fields vs. the submitted query: typing doesn't refetch, submitting does.
  const [origin, setOrigin] = useState(initialQuery?.origin ?? "");
  const [destination, setDestination] = useState(initialQuery?.destination ?? "");
  const [query, setQuery] = useState<Query | null>(initialQuery);

  const [route, setRoute] = useState<RouteResponse | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetchBuildings().then(setBuildings).catch((e) => setError(e));
  }, []);

  // Refetch whenever the query or a display option changes. AbortController
  // cancels a slow earlier request so an old answer can't overwrite a new one.
  useEffect(() => {
    if (!query) return;
    const params = new URLSearchParams({ from: query.origin, to: query.destination });
    if (accessible) params.set("step_free", "1");
    if (units === "metric") params.set("units", "metric");
    window.history.replaceState(null, "", `?${params}`);

    const ctrl = new AbortController();
    setLoading(true);
    setError(null);
    fetchRoute(query.origin, query.destination, accessible, units, ctrl.signal)
      .then((r) => setRoute(r))
      .catch((e) => {
        if (e.name === "AbortError") return;
        setRoute(null);
        setError(e);
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false);
      });
    return () => ctrl.abort();
  }, [query, accessible, units]);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (origin.trim() && destination.trim()) {
      setQuery({ origin: origin.trim(), destination: destination.trim() });
    }
  }

  function swap() {
    setOrigin(destination);
    setDestination(origin);
    if (query) setQuery({ origin: query.destination, destination: query.origin });
  }

  function applySuggestion(name: string) {
    // Replace whichever field held the name the server couldn't match.
    const fixOrigin = error?.query != null && error.query === origin.trim();
    const o = fixOrigin ? name : origin;
    const d = fixOrigin ? destination : name;
    setOrigin(o);
    setDestination(d);
    setQuery({ origin: o.trim(), destination: d.trim() });
  }

  function showFromSchedule(from: string, to: string) {
    setOrigin(from);
    setDestination(to);
    setQuery({ origin: from, destination: to });
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <header className="brand">
          <h1>UCLA Campus Navigator</h1>
          <p>Walking and step-free routes between buildings</p>
        </header>

        <div className="options" role="group" aria-label="Route options">
          <label className="toggle">
            <input type="checkbox" checked={accessible} onChange={(e) => setAccessible(e.target.checked)} />
            <span>Step-free (no stairs)</span>
          </label>
          <div className="segmented" role="radiogroup" aria-label="Units">
            {(["imperial", "metric"] as Units[]).map((u) => (
              <button key={u} type="button" role="radio" aria-checked={units === u}
                className={units === u ? "active" : ""} onClick={() => setUnits(u)}>
                {u === "imperial" ? "ft / mi" : "m / km"}
              </button>
            ))}
          </div>
        </div>

        <nav className="tabs" role="tablist">
          <button role="tab" aria-selected={tab === "route"} className={tab === "route" ? "active" : ""}
            onClick={() => setTab("route")}>Route</button>
          <button role="tab" aria-selected={tab === "schedule"} className={tab === "schedule" ? "active" : ""}
            onClick={() => setTab("schedule")}>Class schedule</button>
        </nav>

        <datalist id="building-names">
          {buildings.map((b) => <option key={b.name} value={b.name} />)}
        </datalist>

        {tab === "route" ? (
          <form className="panel" onSubmit={submit}>
            <label htmlFor="origin">From</label>
            <input id="origin" list="building-names" value={origin} autoComplete="off"
              placeholder="e.g. Royce Hall" onChange={(e) => setOrigin(e.target.value)} />
            <div className="swap-row">
              <button type="button" className="link" onClick={swap} aria-label="Swap from and to">
                ⇅ Swap
              </button>
            </div>
            <label htmlFor="destination">To</label>
            <input id="destination" list="building-names" value={destination} autoComplete="off"
              placeholder="e.g. Boelter Hall" onChange={(e) => setDestination(e.target.value)} />
            <button type="submit" className="primary" disabled={!origin.trim() || !destination.trim()}>
              Get route
            </button>
          </form>
        ) : (
          <SchedulePanel accessible={accessible} units={units} onShowRoute={showFromSchedule} />
        )}

        <div aria-live="polite">
          {loading && <p className="muted">Finding route…</p>}
          {error && (
            <div className="error" role="alert">
              <p>{error.message.split(" Did you mean")[0]}</p>
              {error.suggestions.length > 0 && (
                <div className="chips">
                  <span>Did you mean:</span>
                  {error.suggestions.map((s) => (
                    <button key={s} type="button" className="chip" onClick={() => applySuggestion(s)}>{s}</button>
                  ))}
                </div>
              )}
            </div>
          )}
          {route && !error && <RouteSummary route={route} />}
        </div>

        <footer className="credit">
          Map data © OpenStreetMap contributors. Step-free routes can miss slopes, curbs and elevators.
        </footer>
      </aside>
      <main className="map-wrap">
        <MapView route={error ? null : route} />
      </main>
    </div>
  );
}
