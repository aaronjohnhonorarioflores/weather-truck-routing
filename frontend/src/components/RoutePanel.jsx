import { riskColor, riskLabel } from "../lib/risk";

export default function RoutePanel({ data, selectedRoute, setSelectedRoute }) {
  if (!data) return null;
  return (
    <div className="route-panel">
      <h2>Route options</h2>
      {data.routes.map((route, i) => {
        const s = route.score;
        return (
          <button
            key={i}
            className={`route-card ${i === selectedRoute ? "active" : ""} ${route.recommended ? "recommended" : ""}`}
            onClick={() => setSelectedRoute(i)}
          >
            <div className="route-card-head">
              <span className="route-name">{route.label}</span>
              {route.recommended && <span className="badge">★ Recommended</span>}
              <span className="rank">#{route.rank}</span>
            </div>
            <div className="route-stats">
              <span>{route.distance_miles} mi</span>
              <span>{route.duration_hr} h</span>
            </div>
            <div className="risk-bar">
              <span className="chip" style={{ background: riskColor(3) }}>
                Severe: {s.severe_miles} mi
              </span>
              <span className="chip" style={{ background: riskColor(2) }}>
                High: {s.high_miles} mi
              </span>
              {s.no_travel_miles > 0 && (
                <span className="chip" style={{ background: riskColor(4) }}>
                  No-Travel: {s.no_travel_miles} mi
                </span>
              )}
              <span className="chip neutral">Avg risk: {s.avg_risk}</span>
            </div>
          </button>
        );
      })}

      <h3>Checkpoints — {data.routes[selectedRoute].label}</h3>
      <div className="checkpoint-list">
        {data.routes[selectedRoute].checkpoints.map((cp, i) => (
          <div className="checkpoint-row" key={i}>
            <span className="cp-dot" style={{ background: riskColor(cp.risk_level) }} />
            <span className="cp-mile">Mi {cp.cum_miles}</span>
            <span className="cp-eta">{new Date(cp.eta).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
            <span className="cp-risk" style={{ color: riskColor(cp.risk_level) }}>
              {riskLabel(cp.risk_level)}
            </span>
            <span className="cp-wx">
              {cp.weather.wind_mph.toFixed(0)}mph · {cp.weather.rain_in_hr.toFixed(2)}in
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
