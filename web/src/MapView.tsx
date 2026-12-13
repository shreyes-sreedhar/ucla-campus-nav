import { useEffect } from "react";
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap } from "react-leaflet";
import { latLngBounds } from "leaflet";
import type { RouteResponse } from "./types";

const UCLA_CENTER: [number, number] = [34.0705, -118.443];

// Background map tiles: OpenStreetMap's standard tiles (free, no API key).
// They're muted with a CSS filter on the tile layer only (see .muted-tiles in
// styles.css), so the blue route and red stairs stand out while the map
// itself stays readable. To use another provider later, change url/attribution.
const BASEMAP = {
  url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  maxZoom: 19,
};

const COLORS = {
  route: "#2774AE",     // UCLA blue
  casing: "#ffffff",
  stairs: "#C8102E",    // red: staircases on a normal route
  connector: "#5f6b7a", // dashed: building point <-> path
  origin: "#2774AE",
  destination: "#FFD100", // UCLA gold
};

/** Zoom the map to fit the route whenever it changes. */
function FitToRoute({ route }: { route: RouteResponse | null }) {
  const map = useMap();
  useEffect(() => {
    if (!route) return;
    const pts = [
      ...route.line,
      [route.origin.lat, route.origin.lon] as [number, number],
      [route.destination.lat, route.destination.lon] as [number, number],
    ];
    map.fitBounds(latLngBounds(pts), { padding: [48, 48], maxZoom: 18 });
  }, [route, map]);
  return null;
}

export default function MapView({ route }: { route: RouteResponse | null }) {
  return (
    <MapContainer center={UCLA_CENTER} zoom={16} className="map" aria-label="Campus map">
      <TileLayer
        url={BASEMAP.url}
        attribution={BASEMAP.attribution}
        maxZoom={BASEMAP.maxZoom}
        className="muted-tiles"
      />
      {route && (
        <>
          {route.connectors.map((c, i) => (
            <Polyline key={`c${i}`} positions={c}
              pathOptions={{ color: COLORS.connector, weight: 3, dashArray: "4 7" }} />
          ))}
          {/* White casing under the route keeps it readable over busy map tiles. */}
          <Polyline positions={route.line} pathOptions={{ color: COLORS.casing, weight: 10, opacity: 0.9 }} />
          <Polyline positions={route.line} pathOptions={{ color: COLORS.route, weight: 6 }} />
          {route.stairs.map((s, i) => (
            <Polyline key={`s${i}`} positions={s} pathOptions={{ color: COLORS.stairs, weight: 8 }}>
              <Tooltip sticky>Stairs</Tooltip>
            </Polyline>
          ))}
          <CircleMarker center={[route.origin.lat, route.origin.lon]} radius={9}
            pathOptions={{ color: "#fff", weight: 3, fillColor: COLORS.origin, fillOpacity: 1 }}>
            <Tooltip direction="top" offset={[0, -8]} permanent>{route.origin.name}</Tooltip>
          </CircleMarker>
          <CircleMarker center={[route.destination.lat, route.destination.lon]} radius={9}
            pathOptions={{ color: "#1d2733", weight: 3, fillColor: COLORS.destination, fillOpacity: 1 }}>
            <Tooltip direction="top" offset={[0, -8]} permanent>{route.destination.name}</Tooltip>
          </CircleMarker>
        </>
      )}
      <FitToRoute route={route} />
      <div className="legend" aria-hidden="true">
        <span><i style={{ background: COLORS.route }} />Route</span>
        <span><i style={{ background: COLORS.stairs }} />Stairs</span>
        <span><i className="dashed" />To building</span>
      </div>
    </MapContainer>
  );
}
