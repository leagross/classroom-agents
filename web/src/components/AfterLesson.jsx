import { useEffect, useState } from "react";
import { afterStep, getAfter } from "../lib/api/afterLesson";
import { canRun, loadsSlowly, runCode } from "../lib/codeRunner";
import SimpleText from "./SimpleText";
import UsageNote from "./UsageNote";
import "./AfterLesson.css";

const STAGES = [
  ["questions", "שאלות"],
  ["practice", "תרגול"],
  ["feedback_homework", "משוב ושיעורי בית"],
  ["summary", "סיכום"],
];

/** What a run produced. Always LTR: code output is never Hebrew-directional,
 *  whichever language the surrounding page is in. */
function RunOutput({ result }) {
  return (
    <pre dir="ltr" className={"code-output" + (result.ok ? "" : " error")} role="status">
      {result.lines.map((l, i) => <div key={i} className={l.kind !== "log" ? `co-${l.kind}` : undefined}>{l.text}</div>)}
      {result.ok && result.lines.length === 0 && <div className="cp-muted">(אין פלט — אין console.log בקוד)</div>}
      {result.error && <div className="co-error">{result.timedOut ? "" : "שגיאה: "}{result.error}</div>}
      {result.truncated && <div className="cp-muted">(הפלט נחתך)</div>}
    </pre>
  );
}

/** A text box with its button; the text stays if the request fails. When
 *  `language` is one the browser can run, a "Run" button tries the student's
 *  own code right here — a sandbox for them, with no effect on the AI check
 *  that grades the actual submission. */
function Entry({ label, button, rows = 4, busy, onSend, language }) {
  const [text, setText] = useState("");
  const [result, setResult] = useState(null);
  const [running, setRunning] = useState(false);
  const runnable = canRun(language);

  async function send() {
    if (await onSend(text)) { setText(""); setResult(null); }
  }

  async function run() {
    setRunning(true);
    setResult(await runCode(language, text.trim()));
    setRunning(false);
  }

  return (
    <div className="al-entry">
      <textarea dir="auto" rows={rows} aria-label={label} placeholder={label} value={text}
        onChange={(e) => { setText(e.target.value); setResult(null); }} disabled={busy} />
      <div className="al-actions">
        <button className="btn btn-primary" onClick={send} disabled={busy || !text.trim()}>{button}</button>
        {runnable && (
          <button type="button" className="btn btn-ghost" onClick={run} disabled={busy || running || !text.trim()}>
            {running ? (loadsSlowly(language) ? "טוען את Python (פעם ראשונה לוקח כמה שניות)..." : "מריץ...") : "▶ הרץ בדפדפן"}
          </button>
        )}
      </div>
      {runnable && (
        <p className="cp-muted">
          ההרצה קורית רק אצלך בדפדפן, בלי גישה לרשת או לקבצים, ולא משפיעה על הבדיקה.
        </p>
      )}
      {result && <RunOutput result={result} />}
    </div>
  );
}

function Questions({ state, busy, step }) {
  return (
    <>
      {state.qa.map((q, i) => (
        <details key={i} className="al-card">
          <summary>{q.question}</summary>
          <SimpleText text={q.answer} />
        </details>
      ))}
      {state.current ? (
        <div className="al-card">
          <h4>{state.current.question}</h4>
          <SimpleText text={state.current.answer} />
          {state.current.verified === false && <p className="al-warn">התשובה לא עברה אימות מלא. כדאי לבדוק אותה.</p>}
          <div className="al-actions">
            <button className="btn btn-primary" disabled={busy} onClick={() => step("understood", { understood: true })}>הבנתי</button>
            <button className="btn btn-ghost" disabled={busy} onClick={() => step("understood", { understood: false })}>תסביר אחרת</button>
          </div>
        </div>
      ) : (
        <Entry label="יש לך שאלה על השיעור?" button="שאל" rows={2} busy={busy} onSend={(text) => step("question", { text })} />
      )}
      <button className="btn btn-ghost" disabled={busy} onClick={() => step("practice")}>אין לי עוד שאלות, לתרגול</button>
    </>
  );
}

function Practice({ state, busy, step }) {
  const solved = state.state === "done";
  return (
    <>
      <div className="al-card">
        <h4>{state.exercise.title}</h4>
        <SimpleText text={state.exercise.instructions} />
        <p>פתרון טוב כולל:</p>
        <ul>{state.exercise.criteria.map((c, i) => <li key={i}>{c}</li>)}</ul>
        {state.exercise.track === "code" && (
          <p className="al-note">
            {canRun(state.exercise.language)
              ? "אפשר להריץ את הקוד אצלך בדפדפן לפני ההגשה. הבדיקה עצמה עדיין רק קוראת אותו."
              : "הקוד לא מורץ כאן. הבדיקה קוראת אותו."}
          </p>
        )}
      </div>
      {state.attempts.map((a, i) => (
        <p key={i} className={"al-feedback" + (a.verdict === "accepted" ? " ok" : "")}>
          ניסיון {i + 1}: {a.verdict === "accepted" ? "התקבל" : "צריך תיקון"}. {a.feedback}
        </p>
      ))}
      {!solved && (
        <Entry label="הפתרון שלך" button="הגש לבדיקה" rows={6} busy={busy} language={state.exercise.language}
          onSend={(text) => step("attempt", { text })} />
      )}
      <button className={"btn " + (solved ? "btn-primary" : "btn-ghost")} disabled={busy} onClick={() => step("feedback")}>
        {solved ? "למשוב ולשיעורי הבית" : "להמשיך בלי לפתור"}
      </button>
    </>
  );
}

function Homework({ state, busy, step }) {
  const last = state.submissions.at(-1);
  const passed = state.state === "done";
  return (
    <>
      <div className="al-card"><h4>משוב</h4><SimpleText text={state.feedback} /></div>
      <div className="al-card"><h4>שיעורי בית</h4><SimpleText text={state.homework} /></div>
      {last && (
        <div className={"al-feedback" + (passed ? " ok" : "")} role="status">
          <p>ציון: {last.grade}. {last.feedback}</p>
          {last.gaps.length > 0 && <ul>{last.gaps.map((g, i) => <li key={i}>{g}</li>)}</ul>}
        </div>
      )}
      {!passed && <Entry label="ההגשה שלך" button={last ? "הגש שוב" : "הגש"} rows={6} busy={busy} onSend={(text) => step("homework", { text })} />}
      <button className={"btn " + (passed ? "btn-primary" : "btn-ghost")} disabled={busy} onClick={() => step("finish")}>
        {passed ? "לסיכום" : last ? "לסיכום בלי לתקן" : "לסיכום בלי להגיש"}
      </button>
    </>
  );
}

function Summary({ state }) {
  const s = state.summary;
  return (
    <div className="al-card">
      <h4>סיכום השיעור</h4>
      <ul>{s.goals.map((g, i) => <li key={i}>{g}</li>)}</ul>
      <p>שאלות ששאלת: {s.questions}</p>
      <p>התרגיל: {s.practice_solved ? "נפתר" : "לא נפתר"}</p>
      <p>שיעורי בית: {s.grade === null ? "לא הוגשו" : `ציון ${s.grade}`}</p>
      {(s.gaps.length > 0 || s.unclear.length > 0) && (
        <>
          <p>כדאי לחזור על:</p>
          <ul>{[...s.gaps, ...s.unclear].map((g, i) => <li key={i}>{g}</li>)}</ul>
        </>
      )}
      {s.next_lesson && <p><b>השיעור הבא בסילבוס:</b> {s.next_lesson}</p>}
      {s.course_done && <p><b>זה היה השיעור האחרון בסילבוס.</b></p>}
    </div>
  );
}

const VIEWS = { questions: Questions, practice: Practice, feedback_homework: Homework, summary: Summary };

/** Stages 4-7: what comes after the live lesson. */
export default function AfterLesson({ sessionId }) {
  const [state, setState] = useState(undefined); // undefined while loading
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run(request) {
    setBusy(true);
    setError("");
    try {
      setState(await request());
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    run(async () => (await getAfter(sessionId)) ?? afterStep(sessionId, "start"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId]);

  const step = (name, body) => run(() => afterStep(sessionId, name, body));
  const View = state && VIEWS[state.phase];

  return (
    <div className="al">
      <ol className="al-steps">
        {STAGES.map(([key, label]) => (
          <li key={key} aria-current={state?.phase === key ? "step" : undefined}>{label}</li>
        ))}
      </ol>
      {View && <View key={state.phase} state={state} busy={busy} step={step} />}
      {busy && <p role="status">רגע, חושבים...</p>}
      {error && <p role="alert" className="setup-error">{error}</p>}
      <UsageNote usage={state?.usage} />
    </div>
  );
}
