import { useEffect, useRef, useState } from "react";
import "./ProjectWorkspace.css";

const STATE_LABEL = { locked: "נעול", open: "פעיל", accepted: "התקבל" };

function Attempt({ attempt, index }) {
  const ok = attempt.verdict === "accepted";
  return (
    <div className={"pw-attempt " + (ok ? "ok" : "retry")}>
      <div className="pw-attempt-head">ניסיון {index + 1}: {ok ? "התקבל" : "צריך תיקון"}</div>
      <p>{attempt.feedback}</p>
      {attempt.met.length > 0 && (
        <ul className="pw-met">{attempt.met.map((m, i) => <li key={i}>✓ {m}</li>)}</ul>
      )}
      {attempt.missing.length > 0 && (
        <ul className="pw-missing">{attempt.missing.map((m, i) => <li key={i}>✗ {m}</li>)}</ul>
      )}
    </div>
  );
}

/**
 * The student does the project here, one stage at a time. The checker only
 * reads what is pasted in — it does not run code — and the screen says so,
 * so "accepted" is not mistaken for "tested".
 */
export default function ProjectWorkspace({ record, busy, onStart, onSubmit }) {
  const [text, setText] = useState("");
  const started = useRef(false);
  const { work } = record;
  const units = Object.fromEntries(record.track.courses.flatMap((c) => c.units.map((u) => [u.id, u.title])));

  useEffect(() => {
    if (!work && !started.current) { started.current = true; onStart(); }
  }, [work, onStart]);

  if (!work) return <p className="trk-note">פותח את הפרויקט...</p>;

  const current = work.stages.findIndex((s) => s.state === "open");
  const done = current === -1;

  async function send() {
    if (await onSubmit(current, text)) setText("");
  }

  return (
    <section className="pw">
      <h3>עבודה על הפרויקט</h3>
      <p className="pw-caveat">
        הבדיקה קוראת את מה שהדבקת, ואינה מריצה קוד. כדי שתוצר ייחשב, הדבק את הקוד, את הפלט ואת הטקסטים
        עצמם. ״התקבל״ פירושו שההגשה כוללת את מה שנדרש, לא שהקוד נבדק בריצה.
      </p>

      <ol className="pw-stages">
        {work.stages.map((s, i) => (
          <li key={i} className={"pw-stage " + s.state}>
            <div className="pw-stage-head">
              <span className="pw-badge">{STATE_LABEL[s.state]}</span>
              <span className="pw-unit">אחרי היחידה: {units[s.unit_id] || s.unit_id}</span>
            </div>
            <div className="pw-task">{s.task}</div>
            <div className="pw-output"><b>תוצר נדרש:</b> {s.output}</div>

            {s.attempts.map((a, j) => <Attempt key={j} attempt={a} index={j} />)}

            {i === current && (
              <div className="pw-submit">
                <textarea dir="auto"
                  rows={8} value={text} disabled={busy}
                  placeholder="הדבק כאן את מה שבנית: קוד, פלט ריצה, טקסט..."
                  onChange={(e) => setText(e.target.value)}
                />
                <button className="btn btn-primary" onClick={send} disabled={busy || !text.trim()}>
                  {busy ? "בודק את ההגשה..." : s.attempts.length ? "הגש שוב" : "הגש לבדיקה"}
                </button>
              </div>
            )}
          </li>
        ))}
      </ol>

      {done && <p className="trk-note">כל השלבים התקבלו. הפרויקט הושלם. 🎉</p>}
    </section>
  );
}
