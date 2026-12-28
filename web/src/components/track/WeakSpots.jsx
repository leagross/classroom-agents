import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getWeakSpots } from "../../lib/api/track";

/** What earlier units left unclear, each linking back to its unit. Shows nothing
 *  when there is nothing, and nothing if it can't be loaded: it is a reminder, not
 *  something the course page depends on. */
export default function WeakSpots({ trackId, refreshKey }) {
  const [items, setItems] = useState([]);

  useEffect(() => {
    getWeakSpots(trackId).then((r) => setItems(r.items)).catch(() => setItems([]));
  }, [trackId, refreshKey]);

  if (!items.length) return null;
  return (
    <section className="cp-course-block" aria-label="כדאי לחזור על">
      <h3>🔁 כדאי לחזור על</h3>
      <ul>
        {items.map((w, i) => (
          <li key={i}>
            <Link className="text-link" to={`/courses/${trackId}/unit/${w.unit_id}`}>{w.unit_title}</Link>
            {" — "}{w.text} <span className="cp-muted">({w.label})</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
