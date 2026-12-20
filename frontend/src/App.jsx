import { useState } from "react";
import RouteForm from "./components/RouteForm";
import MapView from "./components/MapView";
import RoutePanel from "./components/RoutePanel";
import ForecastSlider from "./components/ForecastSlider";
import Legend from "./components/Legend";
import { planTrip } from "./api";

export default function App() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [selectedRoute, setSelectedRoute] = useState(0);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [hour, setHour] = useState(0);

  const handleSubmit = async (payload) => {
    setLoading(true);
    setError(null);
    try {
      const result = await planTrip(payload);
      setData(result);
      setSelectedRoute(result.recommended_index ?? 0);
    } catch (e) {
      setError(e.message);
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="layout">
      <aside className="sidebar">
        <RouteForm onSubmit={handleSubmit} loading={loading} />
        {error && <div className="error">{error}</div>}
        <RoutePanel data={data} selectedRoute={selectedRoute} setSelectedRoute={setSelectedRoute} />
      </aside>

      <main className="main">
        <div className="map-wrap">
          <MapView data={data} selectedRoute={selectedRoute} showHeatmap={showHeatmap} hour={hour} />
          <div className="overlay">
            <Legend />
            <label className="heat-toggle">
              <input type="checkbox" checked={showHeatmap} onChange={(e) => setShowHeatmap(e.target.checked)} />
              Weather heatmap
            </label>
          </div>
        </div>
        {data && showHeatmap && (
          <ForecastSlider hour={hour} setHour={setHour} baseTime={data.departure} />
        )}
        {!data && !loading && (
          <div className="empty-hint">Enter a trip and press “Plan route” to see weather-aware options.</div>
        )}
      </main>
    </div>
  );
}
