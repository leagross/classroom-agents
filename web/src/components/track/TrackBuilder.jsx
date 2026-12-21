import { useState } from "react";
import { approveTrack, draftTrack, rejectTrack } from "../../lib/api/track";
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
  const { preview: record, setPreview, loading, error, run, cancel, submit } = usePreviewFlow(
    (g) => draftTrack(g, toProfile(g, intake))
  );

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
      {!isIntakeComplete(goal, intake) && <p className="intake-hint">{missingHint(goal, intake)}</p>}

      <button
        className="btn btn-primary"
        disabled={!hasApiKey || loading || !isIntakeComplete(goal, intake)}
        onClick={build}
      >
        {loading ? "בונה ובודק את המסלול... זה יכול לקחת כמה דקות" : "בנה מסלול"}
      </button>
    </div>
  );
}
