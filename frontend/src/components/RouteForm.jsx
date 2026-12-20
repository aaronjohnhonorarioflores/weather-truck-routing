import { useState } from "react";

// Default departure = next top of the hour, formatted for datetime-local.
function defaultDeparture() {
  const d = new Date();
  d.setMinutes(0, 0, 0);
  d.setHours(d.getHours() + 1);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export default function RouteForm({ onSubmit, loading }) {
  const [origin, setOrigin] = useState("Denver, CO");
  const [destination, setDestination] = useState("Salt Lake City, UT");
  const [departure, setDeparture] = useState(defaultDeparture());
  const [loadLb, setLoadLb] = useState(42000);
  const [interval, setInterval] = useState(25);

  const submit = (e) => {
    e.preventDefault();
    onSubmit({
      origin,
      destination,
      departure: new Date(departure).toISOString(),
      load_lb: Number(loadLb),
      interval_miles: Number(interval),
    });
  };

  return (
    <form className="route-form" onSubmit={submit}>
      <h1>Weather-Aware Truck Routing</h1>
      <label>
        Origin
        <input value={origin} onChange={(e) => setOrigin(e.target.value)} required />
      </label>
      <label>
        Destination
        <input value={destination} onChange={(e) => setDestination(e.target.value)} required />
      </label>
      <label>
        Departure
        <input type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} required />
      </label>
      <label>
        Load weight (lb)
        <input type="number" min="0" value={loadLb} onChange={(e) => setLoadLb(e.target.value)} required />
      </label>
      <label>
        Checkpoint interval
        <select value={interval} onChange={(e) => setInterval(e.target.value)}>
          <option value={10}>Every 10 miles</option>
          <option value={25}>Every 25 miles</option>
          <option value={50}>Every 50 miles</option>
        </select>
      </label>
      <button type="submit" disabled={loading}>
        {loading ? "Planning…" : "Plan route"}
      </button>
    </form>
  );
}
