import type { RouteResponse } from "./types";

export default function RouteSummary({ route }: { route: RouteResponse }) {
  const limited = route.origin_limited || route.destination_limited;
  return (
    <section className="summary" aria-label="Route summary">
      <h2>
        {route.origin.name} <span aria-hidden="true">→</span>
        <span className="sr-only"> to </span> {route.destination.name}
      </h2>
      <div className="stats">
        <div>
          <span className="big">{route.time_text}</span>
          <span className="label">walk</span>
        </div>
        <div>
          <span className="big">{route.distance_text.split(" (")[0]}</span>
          <span className="label">{limited ? "to step-free point" : "distance"}</span>
        </div>
      </div>

      <ul className="facts">
        {route.accessible ? (
          <li className="good">Step-free: no stairs on this route</li>
        ) : route.staircases > 0 ? (
          <li className="warn">
            {route.staircases} {route.staircases === 1 ? "staircase" : "staircases"} (shown in red).
            Turn on Step-free to avoid stairs.
          </li>
        ) : (
          <li className="good">No stairs on this route</li>
        )}
        {route.extra_text && <li>{route.extra_text} longer than the route with stairs</li>}
        {route.via.length > 0 && <li>Via {route.via.join(", ")}</li>}
      </ul>

      {route.origin_limited && (
        <p className="note">
          The path next to <strong>{route.origin.name}</strong> has stairs. This route starts at a
          step-free point {route.origin_gap_text} from the building.
        </p>
      )}
      {route.destination_limited && (
        <p className="note">
          The path next to <strong>{route.destination.name}</strong> has stairs. This route ends at a
          step-free point {route.destination_gap_text} from the building. Look for the accessible
          entrance from there.
        </p>
      )}
    </section>
  );
}
