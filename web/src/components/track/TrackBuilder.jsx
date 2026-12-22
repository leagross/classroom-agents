import { useCallback, useRef, useState } from "react";
import { analyzeGoal, approveProject, approveTrack, defineProject, draftTrack, rejectTrack, startProjectWork, submitStage } from "../../lib/api/track";
import { getYoutubeKey } from "../../lib/api/youtubeKey";
import { searchSources } from "../../lib/youtube";
import { searchReadings } from "../../lib/readings";
import { readTextFiles } from "../../lib/uploads";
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
  const [files, setFiles] = useState([]); // [{title, text}] — the student's own material
  const [fileProblems, setFileProblems] = useState([]);

  async function addFiles(fileList) {
    const { files: read, problems } = await readTextFiles(fileList, files.length);
    setFiles((prev) => [...prev, ...read]);
    setFileProblems(problems);
  }

  // 2.1 analyse, 2.3 research (browser -> YouTube, if a key is set), 2.4-2.5 build.
  async function buildTrack(g) {
    const profile = toProfile(g, intake);
    setNotice("");
    setProgress("מנתח את המטרה...");
    const { sub_topics, prerequisites } = await analyzeGoal(g, profile);
    const sources = [];
    const problems = [];
    setProgress("מחפש חומר קריאה...");
    const readings = await searchReadings(sub_topics);
    sources.push(...readings.sources);
    if (readings.error) problems.push(readings.error);
    const key = getYoutubeKey();
    if (key) {
      const videos = await searchSources(sub_topics, key, (i, n, q) => setProgress(`מחפש סרטונים (${i}/${n}): ${q}`));
      sources.push(...videos.sources);
      if (videos.error) problems.push(videos.error);
    } else {
      problems.push("לא הוגדר מפתח YouTube, לכן אין סרטונים");
    }
    if (problems.length) setNotice(`${problems.join(". ")}. נבנה עם ${sources.length} מקורות חיצוניים.`);
    setProgress("בונה ובודק את המסלול...");
    return draftTrack(g, profile, { sources, sub_topics, prerequisites, uploads: files });
  }

  const { preview: record, setPreview, loading, error, run, cancel, submit } = usePreviewFlow(buildTrack);
  const recordId = useRef(null);
  recordId.current = record?.id;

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

  async function buildProject(feedback = "") {
    const next = await submit(() => defineProject(record.id, feedback));
    if (next) setPreview(next);
    return !!next;
  }

  async function approveFinalProject() {
    const next = await submit(() => approveProject(record.id));
    if (next) setPreview(next);
  }

  const startWork = useCallback(async () => {
    const next = await submit(() => startProjectWork(recordId.current));
    if (next) setPreview(next);
  }, [submit, setPreview]);

  async function submitStageText(index, text) {
    const next = await submit(() => submitStage(record.id, index, text));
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
        onBuildProject={buildProject}
        onApproveProject={approveFinalProject}
        onStartWork={startWork}
        onSubmitStage={submitStageText}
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

      <div className="trk-uploads">
        <label className="intake-label">
          חומר משלך <span className="intake-optional">(לא חובה — קבצי טקסט או Markdown)</span>
        </label>
        <input
          type="file" multiple accept=".txt,.md,text/plain,text/markdown"
          onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }}
        />
        {files.map((f, i) => (
          <div className="trk-upload" key={i}>
            <span>📄 {f.title}</span>
            <button type="button" className="btn btn-ghost"
              onClick={() => setFiles(files.filter((_, j) => j !== i))}>הסר</button>
          </div>
        ))}
        {fileProblems.map((p, i) => <p className="setup-error" key={i}>{p}</p>)}
      </div>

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
