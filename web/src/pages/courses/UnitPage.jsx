import { useCallback, useEffect, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import usePageTitle from "../../hooks/usePageTitle";
import CoursesLayout from "../../components/track/CoursesLayout";
import CourseNav from "../../components/track/CourseNav";
import VideoEmbed from "../../components/track/VideoEmbed";
import { youtubeId } from "../../lib/youtube";
import EnterClassroom from "../../components/track/EnterClassroom";
import Discussion from "../../components/track/Discussion";
import Quiz from "../../components/track/Quiz";
import SimpleText from "../../components/SimpleText";
import useTrackRecord from "../../hooks/useTrackRecord";
import { generateUnit, getUnit } from "../../lib/api/track";
import { KIND } from "../../lib/trackView";
import "../../components/track/Unit.css";

/** One unit as a study page: the material, the project brief, the quiz and
 *  the discussion, in the order they are meant to be done. */
export default function UnitPage() {
  const { id, unitId } = useParams();
  const { record, error: loadError, reload } = useTrackRecord(id);
  const [unit, setUnit] = useState(null);
  usePageTitle(unit?.title);
  const [error, setError] = useState("");
  const [writing, setWriting] = useState(false);

  useEffect(() => {
    let live = true;
    setUnit(null);
    setError("");
    (async () => {
      try {
        let u = await getUnit(id, unitId);
        if (!u.generated) {
          setWriting(true);
          u = await generateUnit(id, unitId);
        }
        if (live) { setUnit(u); reload(); }
      } catch (e) {
        if (live) setError(e.message);
      } finally {
        if (live) setWriting(false);
      }
    })();
    return () => { live = false; };
  }, [id, unitId, reload]);

  const refresh = useCallback(async () => {
    setUnit(await getUnit(id, unitId));
    reload();
  }, [id, unitId, reload]);

  if (loadError) return <CoursesLayout><p role="alert" className="setup-error">{loadError}</p></CoursesLayout>;
  if (!record) return <CoursesLayout><p className="cp-muted">טוען...</p></CoursesLayout>;
  if (!record.approved) return <Navigate to={`/courses/${id}/plan`} replace />;

  const units = record.track.courses.flatMap((c) => c.units);
  const index = units.findIndex((u) => u.id === unitId);
  const next = units[index + 1];
  const p = record.progress.units[unitId] || {};

  return (
    <CoursesLayout sidebar={<CourseNav record={record} activeUnit={unitId} />}>
      <h1>{units[index]?.title}</h1>
      {unit && <p className="cp-muted">{unit.goal}</p>}
      {error && <p role="alert" className="setup-error">{error}</p>}
      {!unit && !error && <p>{writing ? "כותב את חומר היחידה ובודק אותו... זה לוקח כמה דקות." : "טוען..."}</p>}

      {unit && (
        <>
          {unit.components.filter((c) => c.kind !== "quiz" && c.kind !== "discussion").map((c) => (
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
              {c.reading?.kind === "upload" && (
                <>
                  {c.reading.source_chars > c.reading.text.length && (
                    <p className="cp-muted">
                      הקטעים מהקובץ שלך שקשורים ליחידה הזו ({c.reading.text.length.toLocaleString()} מתוך{" "}
                      {c.reading.source_chars.toLocaleString()} תווים). הבוחן נכתב מהם.
                    </p>
                  )}
                  <SimpleText text={c.reading.text} />
                </>
              )}
              {c.url && (youtubeId(c.url)
                ? <VideoEmbed url={c.url} title={c.title} />
                : <a href={c.url} target="_blank" rel="noreferrer noopener">{c.url}</a>)}
              {c.brief && <SimpleText text={c.brief} />}
            </section>
          ))}
          <section className="um-section">
            <h3>{KIND.quiz.icon} בוחן</h3>
            {unit.attempts.length > 0 && <p className="cp-muted">ניסיונות קודמים: {unit.attempts.map((a) => `${a.score}/${a.total}`).join(", ")}</p>}
            <Quiz trackId={id} unit={unit} onGraded={refresh} />
          </section>
          <section className="um-section">
            <h3>{KIND.discussion.icon} דיון</h3>
            <Discussion trackId={id} unit={unit} onChange={refresh} />
          </section>
          <EnterClassroom trackId={id} unitId={unitId} />
          <div className="um-nav">
            <span className={"cp-badge" + (p.done ? " done" : "")}>
              {p.done ? "היחידה הושלמה ✓" : "להשלמה: בוחן ב-75% ומעלה, ולפחות הודעה אחת בדיון"}
            </span>
            {next ? <Link className="btn btn-primary" to={`/courses/${id}/unit/${next.id}`}>ליחידה הבאה</Link>
              : <Link className="btn btn-ghost" to={`/courses/${id}`}>חזרה לקורס</Link>}
          </div>
        </>
      )}
    </CoursesLayout>
  );
}
