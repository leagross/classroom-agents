import { useParams, useNavigate, useLocation } from "react-router-dom";
import { useState } from "react";
import usePageTitle from "../../hooks/usePageTitle";
import CoursesLayout from "../../components/track/CoursesLayout";
import TrackReview from "../../components/track/TrackReview";
import useTrackRecord from "../../hooks/useTrackRecord";
import { applyAdvice, approveProject, approveTrack, defineProject, editTrack } from "../../lib/api/track";

/** The plan as a page of its own: review, change, approve, set the project. */
export default function TrackPlan() {
  usePageTitle("תכנון המסלול");
  const { id } = useParams();
  const navigate = useNavigate();
  const { state } = useLocation();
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
      {loadError && <p role="alert" className="setup-error">{loadError}</p>}
      {!record && !loadError && <p className="cp-muted">טוען...</p>}
      {record && (
        <TrackReview
          record={record} busy={busy} error={error} notice={state?.notice}
          onApprove={() => act(() => approveTrack(id))}
          onRevise={(feedback) => act(() => editTrack(id, feedback))}
          onAdvice={(index) => act(() => applyAdvice(id, index))}
          onBuildProject={(feedback) => act(() => defineProject(id, feedback))}
          onApproveProject={() => act(() => approveProject(id))}
          onCancel={() => navigate("/courses")}
        />
      )}
    </CoursesLayout>
  );
}
