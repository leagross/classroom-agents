import { useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import usePageTitle from "../../hooks/usePageTitle";
import CoursesLayout from "../../components/track/CoursesLayout";
import CourseNav from "../../components/track/CourseNav";
import ProjectWorkspace from "../../components/track/ProjectWorkspace";
import useTrackRecord from "../../hooks/useTrackRecord";
import { startProjectWork, submitStage } from "../../lib/api/track";

export default function ProjectPage() {
  const { id } = useParams();
  const { record, setRecord, error: loadError } = useTrackRecord(id);
  usePageTitle(record?.project?.title);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function act(fn) {
    setBusy(true);
    setError("");
    try { setRecord(await fn()); return true; } catch (e) { setError(e.message); return false; } finally { setBusy(false); }
  }

  if (loadError) return <CoursesLayout><p role="alert" className="setup-error">{loadError}</p></CoursesLayout>;
  if (!record) return <CoursesLayout><p className="cp-muted">טוען...</p></CoursesLayout>;
  if (record.state !== "building_presentations") return <Navigate to={`/courses/${id}/plan`} replace />;

  return (
    <CoursesLayout sidebar={<CourseNav record={record} />}>
      <h1>{record.project.title}</h1>
      <p>{record.project.description}</p>
      <p><b>התוצר הסופי:</b> {record.project.deliverable}</p>
      {error && <p role="alert" className="setup-error">{error}</p>}
      <ProjectWorkspace
        record={record} busy={busy}
        onStart={() => act(() => startProjectWork(id))}
        onSubmit={(i, text) => act(() => submitStage(id, i, text))}
      />
      <Link to={`/courses/${id}`} className="cp-muted">חזרה לקורס</Link>
    </CoursesLayout>
  );
}
