import { useEffect, useState } from "react";
import Modal from "../Modal";
import SimpleText from "../SimpleText";
import { generateUnit, getUnit, gradeUnitQuiz } from "../../lib/api/track";
import { KIND } from "../../lib/trackView";
import "./UnitModal.css";

function Quiz({ trackId, unit, onGraded }) {
  const [answers, setAnswers] = useState(unit.quiz.map(() => null));
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function grade() {
    setBusy(true);
    setError("");
    try {
      const r = await gradeUnitQuiz(trackId, unit.id, answers);
      setResult(r);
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
      {error && <p className="setup-error">{error}</p>}
      {result ? (
        <p className="um-score">ציון: {result.score} מתוך {result.total}</p>
      ) : (
        <button className="btn btn-primary" onClick={grade} disabled={busy}>
          {busy ? "בודק..." : "בדוק תשובות"}{answers.some((a) => a === null) ? " (יש שאלות ללא תשובה)" : ""}
        </button>
      )}
    </div>
  );
}

/** One unit, as the student studies it: readings, quiz, project brief. The
 *  material is written the first time the unit is opened. The discussion is
 *  not here yet. */
export default function UnitModal({ trackId, unitId, onClose }) {
  const [unit, setUnit] = useState(null);
  const [error, setError] = useState("");
  const [writing, setWriting] = useState(false);

  useEffect(() => {
    let live = true;
    (async () => {
      try {
        let u = await getUnit(trackId, unitId);
        if (!u.generated) {
          setWriting(true);
          u = await generateUnit(trackId, unitId);
        }
        if (live) setUnit(u);
      } catch (e) {
        if (live) setError(e.message);
      } finally {
        if (live) setWriting(false);
      }
    })();
    return () => { live = false; };
  }, [trackId, unitId]);

  const refresh = async () => setUnit(await getUnit(trackId, unitId));

  return (
    <Modal open onClose={onClose} className="unit-modal" title={unit?.title || "יחידה"}>
      {error && <p className="setup-error">{error}</p>}
      {!unit && !error && <p>{writing ? "כותב את חומר היחידה ובודק אותו... זה לוקח כמה דקות." : "טוען..."}</p>}
      {unit && (
        <div className="um">
          <p className="um-goal">{unit.goal}</p>
          {unit.components.filter((c) => c.kind !== "quiz").map((c) => (
            <section key={c.index} className="um-section">
              <h3>{KIND[c.kind]?.icon} {KIND[c.kind]?.label}: {c.title}</h3>
              {c.reading?.kind === "written" && (
                <>
                  <SimpleText text={c.reading.text} />
                  {c.reading.verified === false && (
                    <p className="um-warn">הטקסט לא עבר אימות עובדתי מלא. כדאי לבדוק פרטים חשובים במקור נוסף.</p>
                  )}
                </>
              )}
              {c.reading?.kind === "upload" && <SimpleText text={c.reading.text} />}
              {c.url && <a href={c.url} target="_blank" rel="noreferrer noopener">{c.url}</a>}
              {c.brief && <SimpleText text={c.brief} />}
              {c.kind === "discussion" && (
                <p className="um-soon">הדיון על הנושא ״{c.topic}״ עדיין לא מחובר.</p>
              )}
            </section>
          ))}
          <section className="um-section">
            <h3>{KIND.quiz.icon} בוחן</h3>
            {unit.attempts.length > 0 && <p className="um-prev">ניסיונות קודמים: {unit.attempts.map((a) => `${a.score}/${a.total}`).join(", ")}</p>}
            <Quiz key={unit.attempts.length} trackId={trackId} unit={unit} onGraded={refresh} />
          </section>
        </div>
      )}
    </Modal>
  );
}
