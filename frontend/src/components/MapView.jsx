import { useEffect } from "react";
import { MapContainer, TileLayer, Polyline, CircleMarker, Popup, useMap } from "react-leaflet";
import HeatmapLayer from "./HeatmapLayer";
import { riskColor, riskLabel } from "../lib/risk";

function FitBounds({ routes }) {
  const map = useMap();
  useEffect(() => {
    const pts = routes.flatMap((r) => r.geometry);
    if (pts.length) map.fitBounds(pts, { padding: [40, 40] });
  }, [routes, map]);
  return null;
}

export default function MapView({ data, selectedRoute, showHeatmap, hour }) {
  const routes = data?.routes ?? [];
  const center = data ? [data.origin.lat, data.origin.lon] : [39.5, -105];

  return (
    <MapContainer center={center} zoom={6} className="map">
      <TileLayer
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        attribution="&copy; OpenStreetMap contributors"
      />
      {data && <FitBounds routes={routes} />}

      {routes.map((route, i) => {
        const isActive = i === selectedRoute;
        return (
          <Polyline
            key={`line-${i}`}
            positions={route.geometry}
            pathOptions={{
              color: route.recommended ? "#1565c0" : "#8a8f98",
              weight: isActive ? 6 : 3,
              opacity: isActive ? 0.95 : 0.5,
              dashArray: route.recommended ? null : "6 8",
            }}
          />
        );
      })}

      {/* Checkpoints for the selected route only, to keep the map readable. */}
      {routes[selectedRoute]?.checkpoints.map((cp, i) => (
        <CircleMarker
          key={`cp-${i}`}
          center={[cp.lat, cp.lon]}
          radius={7}
          pathOptions={{ color: "#fff", weight: 1.5, fillColor: riskColor(cp.risk_level), fillOpacity: 0.95 }}
        >
          <Popup>
            <strong>Mile {cp.cum_miles}</strong>
            <br />
            Risk: <b style={{ color: riskColor(cp.risk_level) }}>{riskLabel(cp.risk_level)}</b> ({cp.risk_driver})
            <br />
            ETA: {new Date(cp.eta).toLocaleString()}
            <br />
            Wind {cp.weather.wind_mph.toFixed(0)} mph · Rain {cp.weather.rain_in_hr.toFixed(2)} in/hr · Snow{" "}
            {cp.weather.snow_in_hr.toFixed(2)} in/hr
          </Popup>
        </CircleMarker>
      ))}

      {showHeatmap && <HeatmapLayer routes={routes} hour={hour} />}
    </MapContainer>
  );
}
