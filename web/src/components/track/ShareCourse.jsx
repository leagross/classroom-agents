import { useState } from "react";
import { publishTrack, unpublishTrack } from "../../lib/api/track";

/** Sharing is the owner's own act, and says first what will be visible. */
export default function ShareCourse({ record, onChange }) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run(action) {
    setBusy(true);
    setError("");
    try {
      await action(record.id);
      setConfirming(false);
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
          <p className="cp-muted">הקורס בקטלוג. ״עדכון״ יוסיף יחידות שנכתבו מאז ששיתפת.</p>
          <button className="btn btn-ghost" disabled={busy} onClick={() => run(publishTrack)}>עדכון</button>{" "}
          <button className="btn btn-ghost" disabled={busy} onClick={() => run(unpublishTrack)}>הסרה מהקטלוג</button>
        </>
      ) : confirming ? (
        <>
          <p>
            כל מי שנכנס לאתר יוכל לראות ולקחת את: שמות הקורסים והיחידות, הקישורים, הקריאות, הבחנים והנחיות
            הפרויקטונים שכבר נכתבו. הם נכתבו לפי המטרה והרמה שלך, אז כדאי לוודא שאין בהם פרטים אישיים.
          </p>
          <p className="cp-muted">לא משותפים: השם והמייל שלך, הדיונים, הציונים והפרויקט המסכם.</p>
          <button className="btn btn-primary" disabled={busy} onClick={() => run(publishTrack)}>שתף</button>{" "}
          <button className="btn btn-ghost" disabled={busy} onClick={() => setConfirming(false)}>ביטול</button>
        </>
      ) : (
        <button className="btn btn-ghost" onClick={() => setConfirming(true)}>שתף את הקורס בקטלוג</button>
      )}
    </section>
  );
}
