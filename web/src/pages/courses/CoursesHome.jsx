import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import Progress from "../../components/Progress";
import usePageTitle from "../../hooks/usePageTitle";
import CoursesLayout from "../../components/track/CoursesLayout";
import { listTracks } from "../../lib/api/track";
import { getRecentTrackIds } from "../../lib/recentTracks";

export default function CoursesHome() {
  usePageTitle("הקורסים שלי");
  const [tracks, setTracks] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    listTracks(getRecentTrackIds()).then((r) => setTracks(r.tracks)).catch((e) => setError(e.message));
  }, []);

  return (
    <CoursesLayout>
      <h1>הקורסים שלי</h1>
      <p><Link to="/courses/catalog">📚 קטלוג קורסים מוכנים</Link></p>
      {error && <p role="alert" className="setup-error">{error}</p>}
      {tracks === null && !error && <p className="cp-muted">טוען...</p>}
      {tracks && tracks.length === 0 && <p className="cp-muted">עוד אין לך מסלולים. אפשר להתחיל מסלול חדש.</p>}
      <div className="cp-cards">
        {tracks?.map((t) => (
          <Link key={t.id} className="cp-card" to={t.approved ? `/courses/${t.id}` : `/courses/${t.id}/plan`}>
            <h3>{t.title}</h3>
            <Progress done={t.done_units} total={t.total_units} label={`התקדמות: ${t.title}`} />
            <span className="cp-muted">
              {t.approved ? `${t.done_units} מתוך ${t.total_units} יחידות` : "ממתין לאישור התכנון"}
            </span>
          </Link>
        ))}
        <Link className="cp-card" to="/courses/new"><h3>＋ מסלול חדש</h3>
          <span className="cp-muted">מטרה גדולה שמתחלקת לקורסים ויחידות</span></Link>
      </div>
    </CoursesLayout>
  );
}
