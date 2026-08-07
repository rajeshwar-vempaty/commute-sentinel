import { FormEvent, useEffect, useState } from "react";

type Profile = {
  profile_id: string;
  profile_name: string;
  arrival_buffer_minutes: number;
  enabled: boolean;
};

type Assessment = {
  risk_score: number;
  risk_level: string;
  recommended_action: string;
  confidence: number;
  human_readable_reasons: string[];
  created_at: string;
  predicted_departure: string | null;
};

type SourceHealth = {
  source: string;
  status: string;
  feed_age_seconds: number | null;
  message: string | null;
};

type Notification = {
  notification_id: string;
  title: string;
  body: string;
  created_at: string;
};

const API = "";

export function App() {
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [assessment, setAssessment] = useState<Assessment | null>(null);
  const [health, setHealth] = useState<SourceHealth[]>([]);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [error, setError] = useState<string>("");
  const [loading, setLoading] = useState(false);

  async function refresh() {
    const list = await fetch(`${API}/api/v1/profiles`).then((r) => r.json());
    setProfiles(list);
    if (!selected && list[0]) setSelected(list[0].profile_id);
    const h = await fetch(`${API}/api/v1/sources/health`).then((r) => r.json());
    setHealth(h);
  }

  useEffect(() => {
    refresh().catch((e) => setError(String(e)));
  }, []);

  useEffect(() => {
    if (!selected) return;
    fetch(`${API}/api/v1/profiles/${selected}/current-assessment`)
      .then(async (r) => (r.ok ? r.json() : null))
      .then(setAssessment)
      .catch(() => setAssessment(null));
    fetch(`${API}/api/v1/profiles/${selected}/notifications`)
      .then((r) => r.json())
      .then(setNotifications)
      .catch(() => setNotifications([]));
  }, [selected]);

  async function onCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const body = {
      profile_name: String(fd.get("profile_name") || "My commute"),
      timezone: "America/Los_Angeles",
      origin_lat: Number(fd.get("origin_lat")),
      origin_lon: Number(fd.get("origin_lon")),
      destination_lat: Number(fd.get("destination_lat")),
      destination_lon: Number(fd.get("destination_lon")),
      required_arrival_time: String(fd.get("required_arrival_time")),
      normal_departure_time: String(fd.get("normal_departure_time")),
      route_ids: String(fd.get("route_ids") || "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      stop_ids: String(fd.get("stop_ids") || "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      agency_ids: String(fd.get("agency_ids") || "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      corridor_ids: String(fd.get("corridor_ids") || "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      arrival_buffer_minutes: Number(fd.get("arrival_buffer_minutes") || 10),
      fallback_preference: String(fd.get("fallback_preference") || "Use next available trip"),
    };
    const res = await fetch(`${API}/api/v1/profiles`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      setError(await res.text());
      return;
    }
    e.currentTarget.reset();
    await refresh();
  }

  async function evaluate() {
    if (!selected) return;
    setLoading(true);
    setError("");
    try {
      const res = await fetch(`${API}/api/v1/profiles/${selected}/evaluate`, { method: "POST" });
      if (!res.ok) throw new Error(await res.text());
      setAssessment(await res.json());
      setNotifications(
        await fetch(`${API}/api/v1/profiles/${selected}/notifications`).then((r) => r.json()),
      );
      setHealth(await fetch(`${API}/api/v1/sources/health`).then((r) => r.json()));
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  }

  const riskClass = (assessment?.risk_level || "NORMAL").toLowerCase();

  return (
    <div className="page">
      <header className="hero">
        <p className="brand">Commute Sentinel</p>
        <h1>Will you arrive on time?</h1>
        <p className="lede">
          Personalized Bay Area commute risk — not a generic trip planner.
        </p>
      </header>

      {error ? <div className="error">{error}</div> : null}

      <section className="panel">
        <h2>Commute profile</h2>
        <form className="grid" onSubmit={onCreate}>
          <label>
            Name
            <input name="profile_name" defaultValue="Weekday Embarcadero to Millbrae" required />
          </label>
          <label>
            Origin lat
            <input name="origin_lat" defaultValue="37.792874" required />
          </label>
          <label>
            Origin lon
            <input name="origin_lon" defaultValue="-122.396942" required />
          </label>
          <label>
            Destination lat
            <input name="destination_lat" defaultValue="37.599787" required />
          </label>
          <label>
            Destination lon
            <input name="destination_lon" defaultValue="-122.386667" required />
          </label>
          <label>
            Required arrival
            <input name="required_arrival_time" defaultValue="09:00:00" required />
          </label>
          <label>
            Normal departure
            <input name="normal_departure_time" defaultValue="08:05:00" required />
          </label>
          <label>
            Route IDs
            <input name="route_ids" defaultValue="BA:Yellow" />
          </label>
          <label>
            Stop IDs
            <input name="stop_ids" defaultValue="BA:EMBR,BA:MLBR" />
          </label>
          <label>
            Agency IDs
            <input name="agency_ids" defaultValue="BA" />
          </label>
          <label>
            Corridors
            <input name="corridor_ids" defaultValue="US-101,I-280" />
          </label>
          <label>
            Arrival buffer (min)
            <input name="arrival_buffer_minutes" defaultValue="10" />
          </label>
          <label className="full">
            Fallback preference
            <input name="fallback_preference" defaultValue="Take Caltrain if BART is disrupted" />
          </label>
          <button type="submit">Save profile</button>
        </form>
      </section>

      <section className="panel">
        <h2>Monitor</h2>
        <div className="row">
          <select value={selected} onChange={(e) => setSelected(e.target.value)}>
            <option value="">Select profile</option>
            {profiles.map((p) => (
              <option key={p.profile_id} value={p.profile_id}>
                {p.profile_name}
              </option>
            ))}
          </select>
          <button onClick={evaluate} disabled={!selected || loading}>
            {loading ? "Evaluating…" : "Evaluate now"}
          </button>
        </div>

        <div className={`risk risk-${riskClass}`}>
          {assessment ? (
            <>
              <p className="risk-level">{assessment.risk_level}</p>
              <p className="risk-score">Score {assessment.risk_score}</p>
              <p>Action: {assessment.recommended_action.replaceAll("_", " ")}</p>
              <p>Confidence: {assessment.confidence}</p>
              {assessment.predicted_departure ? (
                <p>Suggested departure: {new Date(assessment.predicted_departure).toLocaleString()}</p>
              ) : null}
              <ul>
                {assessment.human_readable_reasons.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
              {assessment.confidence < 0.8 ? (
                <p className="stale">Data confidence is degraded — this is not proof of normal service.</p>
              ) : null}
            </>
          ) : (
            <p className="empty">No assessment yet. Configure a profile and evaluate.</p>
          )}
        </div>
      </section>

      <section className="panel">
        <h2>Source health</h2>
        {health.length === 0 ? (
          <p className="empty">No source health recorded yet.</p>
        ) : (
          <ul className="health">
            {health.map((h) => (
              <li key={h.source} className={`status-${h.status}`}>
                <strong>{h.source}</strong> — {h.status}
                {h.feed_age_seconds != null ? ` (age ${h.feed_age_seconds}s)` : ""}
                {h.message ? ` — ${h.message}` : ""}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="panel">
        <h2>Recent notifications</h2>
        {notifications.length === 0 ? (
          <p className="empty">No notifications yet.</p>
        ) : (
          <ul className="notes">
            {notifications.map((n) => (
              <li key={n.notification_id}>
                <strong>{n.title}</strong>
                <pre>{n.body}</pre>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
