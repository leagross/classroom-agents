import { useState } from "react";
import { KIND, formatMinutes } from "../../lib/trackView";
import "./TrackReview.css";

function Unit({ unit, index, uploads }) {
  const uploadTitle = (id) => uploads.find((u) => u.id === id)?.title;
  return (
    <li className="trk-unit">
      <div className="trk-unit-head">
        <span className="trk-unit-num">{index + 1}</span>
        <div>
          <div className="trk-unit-title">{unit.title}</div>
          <div className="trk-unit-goal">{unit.goal}</div>
        </div>
        <span className="trk-minutes">{formatMinutes(unit.minutes)}</span>
      </div>
      <ul className="trk-components">
        {unit.components.map((c, i) => (
          <li key={i} className={"trk-component kind-" + c.kind}>
            <span className="trk-icon">{KIND[c.kind]?.icon}</span>
            <span className="trk-kind">{KIND[c.kind]?.label}</span>
            {c.upload_id ? (
              <span>{c.title} <span className="trk-topic">הקובץ שלך: {uploadTitle(c.upload_id) || "—"}</span></span>
            ) : c.url ? (
              <a href={c.url} target="_blank" rel="noreferrer noopener">{c.title}</a>
            ) : (
              <span>{c.title}</span>
            )}
            {c.kind === "discussion" && c.topic && <span className="trk-topic">נושא: {c.topic}</span>}
            {c.minutes > 0 && <span className="trk-minutes">{formatMinutes(c.minutes)}</span>}
          </li>
        ))}
      </ul>
    </li>
  );
}

/**
 * The proposal, as the student will study it, with the two answers: approve,
 * or send it back with what to change. "Edit" is a written instruction to
 * the builder (who then re-runs the reviewers), not hand-editing the tree —
 * that keeps every accepted track one that passed the checks.
 */
export default function TrackReview({ record, busy, error, notice, onApprove, onRevise, onCancel }) {
  const [changing, setChanging] = useState(false);
  const [feedback, setFeedback] = useState("");
  const { track } = record;
  const approved = record.approved;

  async function send() {
    if (!feedback.trim()) return;
    if (await onRevise(feedback.trim())) {
      setFeedback("");
      setChanging(false);
    }
  }

  return (
    <div className="trk">
      <header className="trk-header">
        <div>
          <h2>{track.title}</h2>
          <p className="trk-summary">
            {track.courses.length} קורסים · {formatMinutes(track.minutes)} · גרסה {track.version}
            {record.sources_unavailable && " · נבנה בלי מקורות חיצוניים"}
          </p>
        </div>
        {approved && <span className="trk-approved">אושר</span>}
      </header>

      {notice && <p className="trk-note">{notice}</p>}

      {record.feedback && !approved && (
        <p className="trk-note">עודכן לפי הבקשה שלך: ״{record.feedback}״</p>
      )}

      <ol className="trk-courses">
        {track.courses.map((course, ci) => (
          <li key={course.id} className="trk-course">
            <details open={ci === 0}>
              <summary>
                <span className="trk-course-num">קורס {ci + 1}</span>
                <span className="trk-course-title">{course.title}</span>
                <span className="trk-minutes">{course.units.length} יחידות · {formatMinutes(course.minutes)}</span>
              </summary>
              <ul className="trk-units">
                {course.units.map((u, i) => <Unit key={u.id} unit={u} index={i} uploads={record.uploads || []} />)}
              </ul>
            </details>
          </li>
        ))}
      </ol>

      {error && <p className="setup-error track-error">{error}</p>}

      {approved ? (
        <p className="trk-note">
          המסלול אושר. השלב הבא (פרויקט מסכם וההוראה עצמה) עדיין לא מחובר.
        </p>
      ) : changing ? (
        <div className="trk-change">
          <label>מה לשנות? (למשל: יותר תרגול, להוסיף נושא, לקצר את הקורס השני)</label>
          <textarea value={feedback} onChange={(e) => setFeedback(e.target.value)} rows={3} disabled={busy} />
          <div className="plan-actions">
            <button className="btn btn-primary" onClick={send} disabled={busy || !feedback.trim()}>
              {busy ? "מעדכן ובודק..." : "עדכן את המסלול"}
            </button>
            <button className="btn btn-ghost" onClick={() => setChanging(false)} disabled={busy}>חזרה</button>
          </div>
        </div>
      ) : (
        <div className="plan-actions">
          <button className="btn btn-primary" onClick={onApprove} disabled={busy}>
            {busy ? "שומר..." : "אשר מסלול"}
          </button>
          <button className="btn btn-ghost" onClick={() => setChanging(true)} disabled={busy}>רוצה לשנות</button>
          <button className="btn btn-ghost" onClick={onCancel} disabled={busy}>ביטול</button>
        </div>
      )}
    </div>
  );
}
