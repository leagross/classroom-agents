import { Link, Navigate, useParams } from "react-router-dom";
import ShareCourse from "../../components/track/ShareCourse";
import WeakSpots from "../../components/track/WeakSpots";
import UsageNote from "../../components/UsageNote";
import Progress from "../../components/Progress";
import usePageTitle from "../../hooks/usePageTitle";
import CoursesLayout from "../../components/track/CoursesLayout";
import CourseNav from "../../components/track/CourseNav";
import useTrackRecord from "../../hooks/useTrackRecord";
import { formatMinutes } from "../../lib/trackView";

export default function CourseHome() {
  const { id } = useParams();
  const { record, error, reload } = useTrackRecord(id);
  usePageTitle(record?.track?.title);
  if (error) return <CoursesLayout><p role="alert" className="setup-error">{error}</p></CoursesLayout>;
  if (!record) return <CoursesLayout><p className="cp-muted">טוען...</p></CoursesLayout>;
  if (!record.approved) return <Navigate to={`/courses/${id}/plan`} replace />;

  const { track, progress } = record;
  const projectReady = record.state === "building_presentations";
  const next = progress.next_unit;
  const nextTitle = track.courses.flatMap((c) => c.units).find((u) => u.id === next)?.title;

  return (
    <CoursesLayout sidebar={<CourseNav record={record} />}>
      <h1>{track.title}</h1>
      <p className="cp-muted">{track.courses.length} קורסים · {formatMinutes(track.minutes)} · {progress.done_units} מתוך {progress.total_units} יחידות הושלמו</p>
      <UsageNote usage={record.usage} label="עלות בניית הקורס והלמידה בו" />
      <Progress done={progress.done_units} total={progress.total_units} label="התקדמות בקורס" />
      {next ? (
        <Link className="btn btn-primary" to={`/courses/${id}/unit/${next}`}>
          {progress.done_units ? "המשך: " : "התחל: "}{nextTitle}
        </Link>
      ) : <p>כל היחידות הושלמו. 🎉</p>}

      <WeakSpots trackId={id} />

      {track.courses.map((c, ci) => (
        <section key={c.id} className="cp-course-block">
          <h3>קורס {ci + 1}: {c.title}</h3>
          {c.units.map((u) => {
            const p = progress.units[u.id] || {};
            return (
              <Link key={u.id} className="cp-unit-row" to={`/courses/${id}/unit/${u.id}`}>
                <span>{u.title}</span>
                <span className={"cp-badge" + (p.done ? " done" : "")}>
                  {p.done ? "הושלמה" : p.opened ? "בתהליך" : formatMinutes(u.minutes)}
                </span>
              </Link>
            );
          })}
        </section>
      ))}

      <section className="cp-course-block">
        <h3>🛠️ הפרויקט המסכם</h3>
        {projectReady ? (
          <Link className="btn btn-ghost" to={`/courses/${id}/project`}>
            {record.work ? "המשך לעבוד על הפרויקט" : "התחל את הפרויקט"}
          </Link>
        ) : (
          <p className="cp-muted">הפרויקט עוד לא אושר. <Link to={`/courses/${id}/plan`}>לתכנון ולאישור הפרויקט</Link></p>
        )}
      </section>
      <ShareCourse record={record} onChange={reload} />
      <Link to={`/courses/${id}/plan`} className="cp-muted">צפייה בתכנון / שינוי נושאים</Link>
    </CoursesLayout>
  );
}
