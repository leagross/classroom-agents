import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getDashboard } from "../lib/api/dashboard";
import Modal from "./Modal";
import "./DashboardModal.css";

const GAP_LABEL = { homework: "פער בשיעורי הבית", question: "שאלה שלא הובנה עד הסוף" };

export default function DashboardModal({ open, onClose }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    getDashboard().then((d) => {
      setData(d);
      setLoading(false);
    });
  }, [open]);

  return (
    <Modal open={open} onClose={onClose} className="dashboard-modal" title="ההתקדמות שלי">
        {loading && <p>טוען...</p>}
        {!loading && !data && <p>התחבר עם Google כדי לראות את ההתקדמות שלך.</p>}

        {!loading && data && (
          <>
            <div className="dashboard-stats">
              <div className="stat-tile">
                <div className="stat-num">{data.total_lessons}</div>
                <div className="stat-label">שיעורים</div>
              </div>
              <div className="stat-tile">
                <div className="stat-num">{data.completed_lessons}</div>
                <div className="stat-label">הושלמו</div>
              </div>
              <div className="stat-tile">
                <div className="stat-num">{data.in_progress_lessons}</div>
                <div className="stat-label">בתהליך</div>
              </div>
              <div className="stat-tile">
                <div className="stat-num">{data.syllabi.length}</div>
                <div className="stat-label">סילבוסים</div>
              </div>
              {data.average_grade != null && (
                <div className="stat-tile">
                  <div className="stat-num">{data.average_grade}</div>
                  <div className="stat-label">ציון ממוצע בשיעורי בית</div>
                </div>
              )}
            </div>

            {(data.open_gaps.length > 0 || data.track_weak_spots.length > 0) && (
              <>
                <h4>כדאי לחזור על</h4>
                <ul className="dashboard-gaps">
                  {data.open_gaps.map((g, i) => (
                    <li key={"g" + i}><b>{g.topic}</b>: {g.text} <span className="cp-muted">({GAP_LABEL[g.kind]})</span></li>
                  ))}
                  {data.track_weak_spots.flatMap((t) => t.items.map((w, i) => (
                    <li key={`${t.track_id}-${i}`}>
                      <Link className="text-link" to={`/courses/${t.track_id}/unit/${w.unit_id}`}>{w.unit_title}</Link>
                      {" — "}{w.text} <span className="cp-muted">({t.title}, {w.label})</span>
                    </li>
                  )))}
                </ul>
              </>
            )}

            {data.graded_lessons > 0 && (
              <>
                <h4>שיעורי בית שהוגשו</h4>
                <div className="dashboard-syllabi">
                  {data.recent_lessons.filter((l) => l.after?.grade != null).map((l) => (
                    <div className="dashboard-syllabus-row" key={l.id}>
                      <span>{l.topic}</span>
                      <span className="syllabus-progress">{l.after.grade}</span>
                    </div>
                  ))}
                </div>
              </>
            )}

            {data.topics_covered.length > 0 && (
              <>
                <h4>נושאים שנלמדו</h4>
                <div className="topics-chips">
                  {data.topics_covered.map((t, i) => <span className="topic-chip" key={i}>{t}</span>)}
                </div>
              </>
            )}

            {data.syllabi.length > 0 && (
              <>
                <h4>סילבוסים</h4>
                <div className="dashboard-syllabi">
                  {data.syllabi.map((s) => (
                    <div className="dashboard-syllabus-row" key={s.id}>
                      <span>{s.topic}</span>
                      <span className="syllabus-progress">{s.completed_lessons}/{s.total_lessons}</span>
                    </div>
                  ))}
                </div>
              </>
            )}

            {data.total_lessons === 0 && data.syllabi.length === 0 && (
              <p>עוד לא התחלת שיעור. ברגע שתתחיל, ההתקדמות שלך תופיע כאן.</p>
            )}
          </>
        )}
    </Modal>
  );
}
