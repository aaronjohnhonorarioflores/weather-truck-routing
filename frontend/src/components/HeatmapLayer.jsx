import { useEffect, useRef } from "react";
import { useMap } from "react-leaflet";
import L from "leaflet";
import "leaflet.heat";
import { intensity } from "../lib/risk";

// Renders a weather-intensity heatmap along the trip corridor for the selected
// forecast hour. Intensity comes from each checkpoint's precomputed 0-48h
// series, so moving the slider is instant (no refetch).
export default function HeatmapLayer({ routes, hour }) {
  const map = useMap();
  const layerRef = useRef(null);

  useEffect(() => {
    const points = [];
    for (const route of routes) {
      for (const cp of route.checkpoints) {
        const series = cp.forecast_series || [];
        const sample = series[Math.min(hour, series.length - 1)];
        if (!sample) continue;
        points.push([cp.lat, cp.lon, intensity(sample)]);
      }
    }
    if (layerRef.current) {
      map.removeLayer(layerRef.current);
      layerRef.current = null;
    }
    if (points.length) {
      layerRef.current = L.heatLayer(points, {
        radius: 30,
        blur: 22,
        maxZoom: 10,
        max: 1.0,
        gradient: { 0.2: "#2e9e5b", 0.4: "#e0b400", 0.6: "#e8701a", 0.8: "#d8372a", 1.0: "#7b1fa2" },
      }).addTo(map);
    }
    return () => {
      if (layerRef.current) map.removeLayer(layerRef.current);
    };
  }, [routes, hour, map]);

  return null;
}
