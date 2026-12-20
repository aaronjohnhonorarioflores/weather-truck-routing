import { RISK_COLORS, RISK_LABELS } from "../lib/risk";

export default function Legend() {
  return (
    <div className="legend">
      {Object.keys(RISK_LABELS).map((lvl) => (
        <span key={lvl} className="legend-item">
          <i style={{ background: RISK_COLORS[lvl] }} />
          {RISK_LABELS[lvl]}
        </span>
      ))}
    </div>
  );
}
