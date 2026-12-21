import { useState } from "react";
import { analyzeGoal, approveTrack, draftTrack, rejectTrack } from "../../lib/api/track";
import { getYoutubeKey } from "../../lib/api/youtubeKey";
import { searchSources } from "../../lib/youtube";
import usePreviewFlow from "../../hooks/usePreviewFlow";
import { EMPTY_INTAKE, TRACK_TIME_OPTIONS, isIntakeComplete, missingHint, toProfile } from "../../lib/intake";
import IntakeFields from "../IntakeFields";
import TrackReview from "./TrackReview";
import "../SetupForm.css";

/**
 * Stage 2 for a multi-course track: ask for the goal (stage 1's questions),
 * build and review the track on the server, then hand it to TrackReview for
 * the student to approve or send back with a reason.
 */
export default function TrackBuilder({ hasApiKey, onOpenSettings }) {
  const [goal, setGoal] = useState("");
  const [intake, setIntake] = useState(EMPTY_INTAKE);
  const [progress, setProgress] = useState("");
  const [notice, setNotice] = useState("");

  // 2.1 analyse, 2.3 research (browser -> YouTube, if a key is set), 2.4-2.5 build.
  async function buildTrack(g) {
    const profile = toProfile(g, intake);
    setNotice("");
    setProgress("מנתח את המטרה...");
    const { sub_topics, prerequisites } = await analyzeGoal(g, profile);
    let sources = [];
    const key = getYoutubeKey();
    if (key) {
      const found = await searchSources(sub_topics, key, (i, n, q) => setProgress(`מחפש מקורות (${i}/${n}): ${q}`));
      sources = found.sources;
      if (found.error) setNotice(`${found.error}. ממשיך עם ${sources.length} מקורות.`);
    } else {
      setNotice("לא הוגדר מפתח YouTube, לכן המסלול נבנה בלי מקורות חיצוניים.");
    }
    setProgress("בונה ובודק את המסלול...");
    return draftTrack(g, profile, { sources, sub_topics, prerequisites });
  }

  const { preview: record, setPreview, loading, error, run, cancel, submit } = usePreviewFlow(buildTrack);

  async function build() {
    if (!hasApiKey) { onOpenSettings(); return; }
    if (!isIntakeComplete(goal, intake)) return;
    await run(goal.trim());
  }

  async function approve() {
    const next = await submit(() => approveTrack(record.id));
    if (next) setPreview(next);
  }

  async function revise(feedback) {
    const next = await submit(() => rejectTrack(record.id, feedback));
    if (next) setPreview(next);
    return !!next;
  }

  if (record) {
    return (
      <TrackReview
        record={record}
        busy={loading}
        error={error}
        notice={notice}
        onApprove={approve}
        onRevise={revise}
        onCancel={cancel}
      />
    );
  }

  return (
    <div className="setup">
      <h2>מסלול לימוד חדש</h2>
      <p className="subtitle">מטרה גדולה שמתחלקת לכמה קורסים, וכל קורס ליחידות לימוד</p>

      <p>מה המטרה שלך?</p>
      <input
        placeholder="למשל: להפוך למפתח AI מקצועי, להבין ניהול מוצר מאפס..."
        value={goal}
        onChange={(e) => setGoal(e.target.value)}
      />

      <IntakeFields
        topic={goal}
        value={intake}
        onChange={setIntake}
        timeOptions={TRACK_TIME_OPTIONS}
        timeLabel="כמה זמן אתה יכול להקדיש בסך הכל למסלול?"
      />

      {error && <p className="setup-error track-error">{error}</p>}
      {loading && <p className="intake-hint">זה יכול לקחת כמה דקות.</p>}
      {!isIntakeComplete(goal, intake) && <p className="intake-hint">{missingHint(goal, intake)}</p>}

      <button
        className="btn btn-primary"
        disabled={!hasApiKey || loading || !isIntakeComplete(goal, intake)}
        onClick={build}
      >
        {loading ? progress || "בונה..." : "בנה מסלול"}
      </button>
    </div>
  );
}
