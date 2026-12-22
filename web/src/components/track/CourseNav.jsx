import { Link } from "react-router-dom";

/** The course outline as navigation, with each unit's status. */
export default function CourseNav({ record, activeUnit }) {
  const { track, progress } = record;
  return (
    <nav className="cn">
      <Link to={`/courses/${record.id}`} className="cn-title">{track.title}</Link>
      <div className="cn-bar"><span style={{ width: `${progress.total_units ? (100 * progress.done_units) / progress.total_units : 0}%` }} /></div>
      <div className="cn-count">{progress.done_units} מתוך {progress.total_units} יחידות</div>
      {track.courses.map((c, ci) => (
        <div key={c.id} className="cn-course">
          <div className="cn-course-title">קורס {ci + 1}: {c.title}</div>
          {c.units.map((u) => {
            const p = progress.units[u.id] || {};
            return (
              <Link key={u.id} to={`/courses/${record.id}/unit/${u.id}`}
                className={"cn-unit" + (u.id === activeUnit ? " active" : "")}>
                <span className="cn-dot">{p.done ? "✓" : p.opened ? "◐" : "○"}</span>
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
