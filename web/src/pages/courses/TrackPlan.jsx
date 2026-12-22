import { useParams, useNavigate } from "react-router-dom";
import { useState } from "react";
import CoursesLayout from "../../components/track/CoursesLayout";
import TrackReview from "../../components/track/TrackReview";
import useTrackRecord from "../../hooks/useTrackRecord";
import { approveProject, approveTrack, defineProject, editTrack } from "../../lib/api/track";

/** The plan as a page of its own: review, change, approve, set the project. */
export default function TrackPlan() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { record, setRecord, error: loadError } = useTrackRecord(id);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function act(fn) {
    setBusy(true);
    setError("");
    try {
      const next = await fn();
      setRecord(next);
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  return (
    <CoursesLayout>
      {loadError && <p className="setup-error">{loadError}</p>}
      {!record && !loadError && <p className="cp-muted">טוען...</p>}
      {record && (
        <TrackReview
          record={record} busy={busy} error={error}
          onApprove={() => act(() => approveTrack(id))}
          onRevise={(feedback) => act(() => editTrack(id, feedback))}
          onBuildProject={(feedback) => act(() => defineProject(id, feedback))}
          onApproveProject={() => act(() => approveProject(id))}
          onCancel={() => navigate("/courses")}
        />
      )}
    </CoursesLayout>
  );
}
