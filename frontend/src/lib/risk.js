// Shared risk presentation helpers (colors, labels). Must stay in sync with
// the backend's ordinal levels in routing/risk.py.
export const RISK_COLORS = {
  0: "#2e9e5b", // Low
  1: "#e0b400", // Moderate
  2: "#e8701a", // High
  3: "#d8372a", // Severe
  4: "#7b1fa2", // No Travel
};

export const RISK_LABELS = {
  0: "Low",
  1: "Moderate",
  2: "High",
  3: "Severe",
  4: "No Travel",
};

export const riskColor = (level) => RISK_COLORS[level] ?? "#888";
export const riskLabel = (level) => RISK_LABELS[level] ?? "Unknown";

// Classify wind (mph) for the client-side heatmap, mirroring the backend.
export function windLevel(mph) {
  if (mph < 25) return 0;
  if (mph < 35) return 1;
  if (mph < 45) return 2;
  if (mph < 55) return 3;
  return 4;
}
export function rainLevel(v) {
  if (v < 0.1) return 0;
  if (v < 0.25) return 1;
  if (v < 0.5) return 2;
  if (v <= 1.0) return 3;
  return 4;
}
export function snowLevel(v) {
  if (v < 0.5) return 0;
  if (v < 1.0) return 1;
  if (v < 2.0) return 2;
  if (v <= 3.0) return 3;
  return 4;
}

// Overall weather intensity (0..1) at a forecast sample, for heat weighting.
export function intensity(sample) {
  const lvl = Math.max(
    windLevel(sample.wind_mph),
    rainLevel(sample.rain_in_hr),
    snowLevel(sample.snow_in_hr)
  );
  return (lvl + 1) / 5;
}
