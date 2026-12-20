// When unset (local dev) default to the Django dev server. In the production
// container VITE_API_BASE is built as "" so requests are same-origin (relative
// /api/...). A bare host (e.g. from a host-only env) gets an https:// prefix.
const RAW = import.meta.env.VITE_API_BASE ?? "http://localhost:8000";
let base = RAW;
if (base && !/^https?:\/\//.test(base)) base = `https://${base}`;
const API_BASE = base.replace(/\/$/, "");

export async function planTrip(payload) {
  const res = await fetch(`${API_BASE}/api/plan/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || "Request failed");
  }
  return data;
}
