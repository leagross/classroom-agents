import { useState } from "react";
import { KIND, formatMinutes } from "../../lib/trackView";
import { Link } from "react-router-dom";
import { DEPTH_OPTIONS } from "../../lib/intake";
import "./TrackReview.css";

function Unit({ unit, index, uploads, onOpen }) {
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
        {onOpen && <Link className="btn btn-ghost trk-open" to={onOpen(unit.id)}>פתח יחידה</Link>}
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
function EditSummary({ edit, request }) {
  const list = (label, items) => items.length > 0 && <li>{label}: {items.join(", ")}</li>;
  return (
    <div className="trk-note trk-edit">
      <b>עודכן לפי הבקשה: ״{request}״</b>
      {edit.summary && <p>{edit.summary}</p>}
      <ul>
        {list("נוספו", edit.added)}
        {list("הוסרו", edit.removed)}
        {list("עודכנו", edit.replaced)}
        <li>לא שונו: {edit.unchanged_units} יחידות</li>
      </ul>
      {edit.project_reset && (
        <p>הפרויקט המסכם כבר לא התאים לשינוי ולכן הוסר. אחרי שתאשר את המסלול אפשר לתכנן אותו מחדש.</p>
      )}
    </div>
  );
}

function Project({ record, busy, onBuild, onApprove }) {
  const [changing, setChanging] = useState(false);
  const [feedback, setFeedback] = useState("");
  const { project } = record;
  const units = Object.fromEntries(record.track.courses.flatMap((c) => c.units.map((u) => [u.id, u.title])));
  const final = record.state === "building_presentations";

  async function send() {
    if (await onBuild(feedback.trim())) { setFeedback(""); setChanging(false); }
  }

  if (!project || !project.title) {
    return (
      <section className="trk-project">
        <h3>פרויקט מסכם</h3>
        <p>פרויקט אחד שנבנה לאורך כל המסלול: בכל קורס מוסיפים לו חלק, ובסוף יש משהו להראות.</p>
        <button className="btn btn-primary" onClick={() => onBuild("")} disabled={busy}>
          {busy ? "מתכנן פרויקט..." : "תכנן פרויקט מסכם"}
        </button>
      </section>
    );
  }

  return (
    <section className="trk-project">
      <h3>פרויקט מסכם: {project.title}{final && <span className="trk-approved"> אושר</span>}</h3>
      <p>{project.description}</p>
      <p className="trk-deliverable"><b>התוצר הסופי:</b> {project.deliverable}</p>
      <ol className="trk-stages">
        {project.stages.map((st, i) => (
          <li key={i}>
            <span className="trk-stage-unit">אחרי היחידה: {units[st.unit_id] || st.unit_id}</span>
            <div>{st.task}</div>
            <div className="trk-stage-out">תוצר: {st.output}</div>
          </li>
        ))}
      </ol>
      {final ? (
        <Link className="btn btn-primary" to={`/courses/${record.id}`}>התחל ללמוד ←</Link>
      ) : changing ? (
        <div className="trk-change">
          <label>מה לשנות בפרויקט?</label>
          <textarea dir="auto" placeholder="כתוב כאן..." value={feedback} onChange={(e) => setFeedback(e.target.value)} rows={3} disabled={busy} />
          <div className="plan-actions">
            <button className="btn btn-primary" onClick={send} disabled={busy || !feedback.trim()}>
              {busy ? "מעדכן ובודק..." : "עדכן את הפרויקט"}
            </button>
            <button className="btn btn-ghost" onClick={() => setChanging(false)} disabled={busy}>חזרה</button>
          </div>
        </div>
      ) : (
        <div className="plan-actions">
          <button className="btn btn-primary" onClick={onApprove} disabled={busy}>אשר פרויקט</button>
          <button className="btn btn-ghost" onClick={() => setChanging(true)} disabled={busy}>רוצה לשנות</button>
        </div>
      )}
    </section>
  );
}

const DEPTH_LABEL = Object.fromEntries(DEPTH_OPTIONS.map((o) => [o.value, o.label]));

export default function TrackReview({ record, busy, error, notice, onApprove, onRevise, onAdvice, onBuildProject, onApproveProject, onCancel }) {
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

      {!approved && record.review_notes?.length > 0 && (
        <section className="trk-note trk-remarks" aria-label="הערות הבודק האוטומטי">
          <b>הבודק האוטומטי עדיין מעיר על המסלול</b>
          <ul>{record.review_notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
          {record.advice ? (
            <>
              <p>{record.advice.diagnosis}</p>
              <p><b>איך להמשיך?</b></p>
              <div className="trk-options">
                {record.advice.options.map((o, i) => (
                  <button key={i} type="button" className="trk-option" disabled={busy} onClick={() => onAdvice(i)}>
                    <b>{o.label}</b>
                    <span>{o.effect}</span>
                    {(o.total_minutes || o.depth) && (
                      <span className="trk-option-change">
                        {o.total_minutes ? `תקציב חדש: ${formatMinutes(o.total_minutes)}. ` : ""}
                        {o.depth ? `עומק חדש: ${DEPTH_LABEL[o.depth]}.` : ""}
                      </span>
                    )}
                  </button>
                ))}
              </div>
              <span>
                אפשר גם לאשר את המסלול כמו שהוא, או ללחוץ "רוצה לשנות" ולבקש משהו אחר.
                {busy && " מעדכן את המסלול, זה יכול לקחת כמה דקות."}
              </span>
            </>
          ) : (
            <span>
              התיקון האוטומטי לא הצליח אחרי כמה סבבים, לרוב כי הנושאים רבים מהזמן שהקצית. אפשר לאשר כמו שהוא,
              או ללחוץ "רוצה לשנות" ולבקש למשל לפצל יחידה, להוסיף זמן או להוריד נושא.
            </span>
          )}
        </section>
      )}

      {record.last_edit && <EditSummary edit={record.last_edit} request={record.feedback} />}

      <ol className="trk-courses">
        {track.courses.map((course, ci) => (
          <li key={course.id} className="trk-course">
            <details open={ci === 0}>
              <summary>
                <span className="trk-course-num">קורס {ci + 1}</span>
                <span className="trk-course-title">{course.title}</span>
                <span className="trk-minutes">{course.units.length === 1 ? "יחידה אחת" : `${course.units.length} יחידות`} · {formatMinutes(course.minutes)}</span>
              </summary>
              <ul className="trk-units">
                {course.units.map((u, i) => <Unit key={u.id} unit={u} index={i} uploads={record.uploads || []}
                  onOpen={approved ? (uid) => `/courses/${record.id}/unit/${uid}` : null} />)}
              </ul>
            </details>
          </li>
        ))}
      </ol>

      {error && <p role="alert" className="setup-error track-error">{error}</p>}

      {changing ? (
        <div className="trk-change">
          <label>מה לשנות? (למשל: להחליף יחידה, להוסיף נושא ולקצר במקום אחר, להסיר קורס)</label>
          <textarea dir="auto" placeholder="כתוב כאן..." value={feedback} onChange={(e) => setFeedback(e.target.value)} rows={3} disabled={busy} />
          <div className="plan-actions">
            <button className="btn btn-primary" onClick={send} disabled={busy || !feedback.trim()}>
              {busy ? "מעדכן ובודק..." : "עדכן את המסלול"}
            </button>
            <button className="btn btn-ghost" onClick={() => setChanging(false)} disabled={busy}>חזרה</button>
          </div>
        </div>
      ) : approved ? (
        <>
          <Project record={record} busy={busy} onBuild={onBuildProject} onApprove={onApproveProject} />
          {!record.work && (
            <button className="btn btn-ghost" onClick={() => setChanging(true)} disabled={busy}>
              רוצה לשנות נושאים במסלול
            </button>
          )}
        </>
      ) : (
        <>
        {!record.uploads?.length && !record.from_catalog && (
          <p className="trk-note">
            קורס מאושר משותף בקטלוג, וכל מי שנכנס לאתר יוכל ללמוד אותו, כולל הקריאות שייכתבו לפי המטרה שלך.
            אפשר להסיר אותו בעמוד הקורס.
          </p>
        )}
        <div className="plan-actions">
          <button className="btn btn-primary" onClick={onApprove} disabled={busy}>
            {busy ? "שומר..." : "אשר מסלול"}
          </button>
          <button className="btn btn-ghost" onClick={() => setChanging(true)} disabled={busy}>רוצה לשנות</button>
          <button className="btn btn-ghost" onClick={onCancel} disabled={busy}>ביטול</button>
        </div>
        </>
      )}
    </div>
  );
}
