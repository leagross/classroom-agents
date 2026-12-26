import { useState } from "react";
import { publishTrack, unpublishTrack } from "../../lib/api/track";

/** Approved courses are shared by themselves; here the owner sees that, and can stop it. */
export default function ShareCourse({ record, onChange }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run(action) {
    setBusy(true);
    setError("");
    try {
      await action(record.id);
      await onChange();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="cp-course-block">
      <h3>📚 שיתוף בקטלוג</h3>
      {error && <p role="alert" className="setup-error">{error}</p>}
      {record.from_catalog ? (
        <p className="cp-muted">הקורס הזה נלקח מהקטלוג.</p>
      ) : record.uploads.length > 0 ? (
        <p className="cp-muted">הקורס נבנה עם קבצים שהעלית, ולכן לא ניתן לשתף אותו.</p>
      ) : record.catalog_id ? (
        <>
          <p className="cp-muted">
            הקורס משותף בקטלוג, ויחידות חדשות שייכתבו יתווספו אליו. לא משותפים: השם והמייל שלך, הדיונים,
            הציונים והפרויקט המסכם.
          </p>
          <button className="btn btn-ghost" disabled={busy} onClick={() => run(unpublishTrack)}>הסרה מהקטלוג</button>
        </>
      ) : (
        <>
          <p className="cp-muted">הקורס לא משותף. שיתוף יציג לכל מי שנכנס לאתר את היחידות, הקריאות והבחנים.</p>
          <button className="btn btn-ghost" disabled={busy} onClick={() => run(publishTrack)}>שתף את הקורס בקטלוג</button>
        </>
      )}
    </section>
  );
}
