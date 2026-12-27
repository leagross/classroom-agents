import { useState } from "react";
import { useNavigate } from "react-router-dom";
import ReportCourse from "./ReportCourse";
import { takeCourse } from "../../lib/api/track";
import { rememberTrack } from "../../lib/recentTracks";
import { DEPTH_OPTIONS, LEVEL_LABEL } from "../../lib/intake";
import { formatMinutes } from "../../lib/trackView";

const DEPTH_LABEL = Object.fromEntries(DEPTH_OPTIONS.map((o) => [o.value, o.label]));

/** Ready courses, each with its outline and a button that makes it yours. */
export default function CatalogCards({ courses }) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  async function take(id) {
    setBusy(id);
    setError("");
    try {
      const { track_id } = await takeCourse(id);
      rememberTrack(track_id);
      navigate(`/courses/${track_id}`);
    } catch (e) {
      setError(e.message);
      setBusy("");
    }
  }

  return (
    <>
      {error && <p role="alert" className="setup-error">{error}</p>}
      <div className="cp-cards">
        {courses.map((c) => (
          <div className="cp-card" key={c.id}>
            <h3>{c.title}</h3>
            <span className="cp-muted">
              {LEVEL_LABEL[c.level]} · {DEPTH_LABEL[c.depth]} · {formatMinutes(c.minutes)}
              {" · "}{c.written_units} מתוך {c.units} יחידות כתובות
            </span>
            <details>
              <summary>מה לומדים</summary>
              {c.courses.map((k) => (
                <div key={k.title}>
                  <b>{k.title}</b>
                  <ul>{k.units.map((u) => <li key={u}>{u}</li>)}</ul>
                </div>
              ))}
            </details>
            <button className="btn btn-primary" onClick={() => take(c.id)} disabled={!!busy}>
              {busy === c.id ? "מוסיף..." : "ללמוד את הקורס הזה"}
            </button>
            <ReportCourse entryId={c.id} title={c.title} />
          </div>
        ))}
      </div>
    </>
  );
}
