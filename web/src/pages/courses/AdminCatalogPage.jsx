import { useCallback, useEffect, useState } from "react";
import CoursesLayout from "../../components/track/CoursesLayout";
import SimpleText from "../../components/SimpleText";
import usePageTitle from "../../hooks/usePageTitle";
import { dismissReports, listReported, removeCourse } from "../../lib/api/track";

/** Reported courses, for an admin: read what was flagged, then remove or keep. */
export default function AdminCatalogPage() {
  usePageTitle("דיווחים בקטלוג");
  const [courses, setCourses] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(
    () => listReported().then((r) => setCourses(r.courses)).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);

  async function act(action, id, question) {
    if (question && !window.confirm(question)) return;
    setError("");
    try {
      await action(id);
      await load();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <CoursesLayout>
      <h1>דיווחים בקטלוג</h1>
      {error && <p role="alert" className="setup-error">{error}</p>}
      {courses?.length === 0 && <p className="cp-muted">אין דיווחים פתוחים.</p>}
      {courses?.map((c) => (
        <section key={c.id} className="cp-course-block">
          <h3>{c.title}</h3>
          <p>{c.status === "hidden" ? "מוסתר עד להחלטה" : c.status === "unlisted" ? "הוסר על ידי היוצר" : "מוצג בקטלוג"}</p>
          <ul>{c.reports.map((r, i) => <li key={i}><b>{r.reason}</b>{r.note && `: ${r.note}`}</li>)}</ul>
          <details>
            <summary>תוכן הקורס</summary>
            {c.courses.map((k) => <p key={k.title}><b>{k.title}:</b> {k.units.join(", ")}</p>)}
            {c.texts.map((t, i) => <SimpleText key={i} text={t} />)}
          </details>
          <button className="btn btn-primary"
            onClick={() => act(removeCourse, c.id, `להסיר לצמיתות את "${c.title}"? אי אפשר לבטל.`)}>הסרה לצמיתות</button>{" "}
          <button className="btn btn-ghost" onClick={() => act(dismissReports, c.id)}>הקורס תקין</button>
        </section>
      ))}
    </CoursesLayout>
  );
}
