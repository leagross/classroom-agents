import { useState } from "react";
import { gradeUnitQuiz } from "../../lib/api/track";

// The same threshold as PASS_RATIO in backend/track_service.py.
const PASS_RATIO = 0.75;

export default function Quiz({ trackId, unit, onGraded }) {
  const [answers, setAnswers] = useState(unit.quiz.map(() => null));
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function grade() {
    setBusy(true);
    setError("");
    try {
      setResult(await gradeUnitQuiz(trackId, unit.id, answers));
      onGraded();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="um-quiz">
      {!unit.quiz_grounded && (
        <p className="um-warn">אין ביחידה טקסט שנכתב כאן, ולכן הבוחן נכתב מנושא היחידה בלבד ולא ממה שקראת בקישורים.</p>
      )}
      {unit.quiz.map((q, qi) => (
        <fieldset key={qi} disabled={!!result || busy} className={result ? (result.results[qi].correct ? "ok" : "bad") : ""}>
          <legend>{qi + 1}. {q.question}</legend>
          {q.options.map((o, oi) => (
            <label key={oi} className={result && result.results[qi].correct_index === oi ? "right" : ""}>
              <input type="radio" name={"q" + qi} checked={answers[qi] === oi}
                onChange={() => setAnswers(answers.map((a, i) => (i === qi ? oi : a)))} />
              {o}
            </label>
          ))}
          {result && <p className="um-expl">{result.results[qi].correct ? "נכון. " : "לא נכון. "}{result.results[qi].explanation}</p>}
        </fieldset>
      ))}
      {error && <p role="alert" className="setup-error">{error}</p>}
      {result ? (
        <>
          <p className="um-score" role="status">
            ציון: {result.score} מתוך {result.total}.{" "}
            {result.score / result.total >= PASS_RATIO ? "עברת את הבוחן." : "כדי לסיים את היחידה צריך לפחות 75%."}
          </p>
          <button className="btn btn-ghost" onClick={() => { setResult(null); setAnswers(unit.quiz.map(() => null)); }}>
            נסה שוב
          </button>
        </>
      ) : (
        <button className="btn btn-primary" onClick={grade} disabled={busy}>
          {busy ? "בודק..." : "בדוק תשובות"}{answers.some((a) => a === null) ? " (יש שאלות ללא תשובה)" : ""}
        </button>
      )}
    </div>
  );
}
