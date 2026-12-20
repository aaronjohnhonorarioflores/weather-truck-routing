export default function ForecastSlider({ hour, setHour, baseTime }) {
  const label = baseTime
    ? new Date(new Date(baseTime).getTime() + hour * 3600 * 1000).toLocaleString()
    : `+${hour}h`;
  return (
    <div className="forecast-slider">
      <div className="slider-head">
        <span>Weather heatmap forecast</span>
        <strong>+{hour}h · {label}</strong>
      </div>
      <input
        type="range"
        min="0"
        max="48"
        value={hour}
        onChange={(e) => setHour(Number(e.target.value))}
      />
      <div className="slider-ticks">
        <span>now</span>
        <span>+24h</span>
        <span>+48h</span>
      </div>
    </div>
  );
}
