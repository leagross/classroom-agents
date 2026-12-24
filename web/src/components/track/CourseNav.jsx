import { Link } from "react-router-dom";
import Progress from "../Progress";

/** The course outline as navigation, with each unit's status. */
export default function CourseNav({ record, activeUnit }) {
  const { track, progress } = record;
  return (
    <nav className="cn" aria-label="יחידות הקורס">
      <Link to={`/courses/${record.id}`} className="cn-title">{track.title}</Link>
      <Progress className="cn-bar" done={progress.done_units} total={progress.total_units} label="התקדמות בקורס" />
      <div className="cn-count">{progress.done_units} מתוך {progress.total_units} יחידות</div>
      {track.courses.map((c, ci) => (
        <div key={c.id} className="cn-course">
          <div className="cn-course-title">קורס {ci + 1}: {c.title}</div>
          {c.units.map((u) => {
            const p = progress.units[u.id] || {};
            return (
              <Link key={u.id} to={`/courses/${record.id}/unit/${u.id}`}
                className={"cn-unit" + (u.id === activeUnit ? " active" : "")}>
                <span className="cn-dot" aria-hidden="true">{p.done ? "✓" : p.opened ? "◐" : "○"}</span>
                <span className="sr-only">{p.done ? "הושלמה: " : p.opened ? "בתהליך: " : "טרם נפתחה: "}</span>
                {u.title}
              </Link>
            );
          })}
        </div>
      ))}
      <Link to={`/courses/${record.id}/project`} className="cn-unit cn-project">🛠️ הפרויקט המסכם</Link>
    </nav>
  );
}
