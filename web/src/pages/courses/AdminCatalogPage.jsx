import { useCallback, useEffect, useState } from "react";
import CoursesLayout from "../../components/track/CoursesLayout";
import SimpleText from "../../components/SimpleText";
import usePageTitle from "../../hooks/usePageTitle";
import { dismissReports, listReported, removeCourse, restoreCourse } from "../../lib/api/track";

/** Reported courses, for an admin: read what was flagged, then remove or keep.
 *  Removal takes a course out of the catalog but does not erase it — it stays
 *  listed below so a mistake, or an abused admin account, can be undone. */
export default function AdminCatalogPage() {
  usePageTitle("דיווחים בקטלוג");
  const [data, setData] = useState(null); // { courses, removed }
  const [error, setError] = useState("");

  const load = useCallback(() => listReported().then(setData).catch((e) => setError(e.message)), []);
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
      {data?.courses.length === 0 && <p className="cp-muted">אין דיווחים פתוחים.</p>}
      {data?.courses.map((c) => (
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
            onClick={() => act(removeCourse, c.id, `להסיר את "${c.title}" מהקטלוג? אפשר לשחזר אחר כך למטה.`)}>
            הסרה מהקטלוג
          </button>{" "}
          <button className="btn btn-ghost" onClick={() => act(dismissReports, c.id)}>הקורס תקין</button>
        </section>
      ))}

      {data?.removed.length > 0 && (
        <>
          <h2>הוסרו</h2>
          <p className="cp-muted">
            לא נמחקו — אפשר לשחזר כל אחד מהם. אם זה קרה בלי שעשית את זה, זה סימן שמישהו אחר נכנס לחשבון המנהל.
          </p>
          {data.removed.map((c) => (
            <section key={c.id} className="cp-course-block">
              <h3>{c.title}</h3>
              <button className="btn btn-ghost" onClick={() => act(restoreCourse, c.id)}>שחזור לקטלוג</button>
            </section>
          ))}
        </>
      )}
    </CoursesLayout>
  );
}
