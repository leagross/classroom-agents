import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { openUnitClassroom } from "../../lib/api/track";

/** From a unit into the live classroom, where the teacher and two classmates
 *  practise the unit's material with the student. */
export default function EnterClassroom({ trackId, unitId }) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function enter() {
    setBusy(true);
    setError("");
    try {
      const { session_id } = await openUnitClassroom(trackId, unitId);
      const back = encodeURIComponent(`/courses/${trackId}/unit/${unitId}`);
      navigate(`/app?lesson=${session_id}&back=${back}`);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  return (
    <section className="um-section">
      <h3>🎓 כיתה חיה</h3>
      <p className="cp-muted">
        שיעור תרגול עם המורה ושני תלמידים, שמתוכנן לפי החומר של היחידה ולפי מה שטעית בבוחן. לא חובה.
        השיעור עולה טוקנים נוספים.
      </p>
      {error && <p role="alert" className="setup-error">{error}</p>}
      <button className="btn btn-primary" onClick={enter} disabled={busy}>
        {busy ? "מכין את השיעור..." : "כניסה לכיתה"}
      </button>
    </section>
  );
}
