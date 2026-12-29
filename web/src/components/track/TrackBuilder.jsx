import CostEstimate from "./CostEstimate";
import CatalogCards from "./CatalogCards";
import { useRef, useState } from "react";
import { analyzeGoal, draftTrack, listCatalog } from "../../lib/api/track";
import { getYoutubeKey } from "../../lib/api/youtubeKey";
import { searchSources } from "../../lib/youtube";
import { searchReadings } from "../../lib/readings";
import { readUploads } from "../../lib/uploads";
import { researchNotice } from "../../lib/researchNotice";
import { searchCatalog } from "../../lib/catalog";
import usePreviewFlow from "../../hooks/usePreviewFlow";
import { EMPTY_INTAKE, TRACK_TIME_OPTIONS, isIntakeComplete, missingHint, toProfile } from "../../lib/intake";
import IntakeFields from "../IntakeFields";
import "../SetupForm.css";

/**
 * Stage 2 for a multi-course track: ask for the goal (stage 1's questions),
 * build and review the track on the server, then hand it to TrackReview for
 * the student to approve or send back with a reason.
 */
export default function TrackBuilder({ hasApiKey, onOpenSettings, onDrafted }) {
  const [goal, setGoal] = useState("");
  const [intake, setIntake] = useState(EMPTY_INTAKE);
  const [progress, setProgress] = useState("");
  const research = useRef({ problems: [], videosFound: 0 }); // what the search found, for the notice on the plan
  const [files, setFiles] = useState([]); // [{title, text}] — the student's own material
  const [fileProblems, setFileProblems] = useState([]);
  const [fileNotes, setFileNotes] = useState([]);

  // Ready courses found for this goal, shown before anything is built.
  const [ready, setReady] = useState(null); // { goal, courses }
  const [checking, setChecking] = useState(false);
  const matches = ready?.goal === goal.trim() ? ready.courses : [];

  async function addFiles(fileList) {
    const { files: read, problems, notes } = await readUploads(fileList, files.length);
    setFiles((prev) => [...prev, ...read]);
    setFileProblems(problems);
    setFileNotes(notes);
  }

  // 2.1 analyse, 2.3 research (browser -> YouTube, if a key is set), 2.4-2.5 build.
  async function buildTrack(g) {
    const profile = toProfile(g, intake);
    research.current = { problems: [], videosFound: 0 };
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
      research.current.videosFound = videos.sources.length;
      if (videos.error) problems.push(videos.error);
    } else {
      problems.push("לא הוגדר מפתח YouTube (בכפתור 🔑), ולכן המסלול נבנה בלי סרטונים");
    }
    research.current.problems = problems;
    setProgress("בונה ובודק את המסלול...");
    return draftTrack(g, profile, { sources, sub_topics, prerequisites, uploads: files });
  }

  const { loading, error, run } = usePreviewFlow(buildTrack);

  // First look in the catalog: taking a ready course costs nothing.
  async function check() {
    if (!isIntakeComplete(goal, intake)) return;
    setChecking(true);
    let found = [];
    try {
      found = searchCatalog((await listCatalog()).courses, goal).slice(0, 3);
    } catch {
      // The check only saves money; if it fails, building still works.
    }
    setChecking(false);
    if (found.length) setReady({ goal: goal.trim(), courses: found });
    else await build();
  }

  async function build() {
    if (!hasApiKey) { onOpenSettings(); return; }
    setReady(null);
    const record = await run(goal.trim());
    if (record) onDrafted(record, researchNotice({ ...research.current, track: record.track }));
  }

  return (
    <div className="setup">
      <h2>מסלול לימוד חדש</h2>
      <p className="subtitle">מטרה גדולה שמתחלקת לכמה קורסים, וכל קורס ליחידות לימוד</p>

      <p>מה המטרה שלך?</p>
      <input
        dir="auto"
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
          חומר משלך <span className="intake-optional">(לא חובה — קבצי טקסט, Markdown או PDF)</span>
        </label>
        <input
          type="file" multiple aria-label="העלאת חומר לימוד (קבצי טקסט, Markdown או PDF)" accept=".txt,.md,.pdf,text/plain,text/markdown,application/pdf"
          onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }}
        />
        {files.map((f, i) => (
          <div className="trk-upload" key={i}>
            <span>📄 {f.title}</span>
            <button type="button" className="btn btn-ghost"
              onClick={() => setFiles(files.filter((_, j) => j !== i))}>הסר</button>
          </div>
        ))}
        {fileProblems.map((p, i) => <p role="alert" className="setup-error" key={i}>{p}</p>)}
        {fileNotes.map((n, i) => <p role="status" className="intake-hint" key={i}>{n}</p>)}
      </div>

      <CostEstimate minutes={intake.time_budget_minutes} uploads={files.length} />

      {error && <p role="alert" className="setup-error track-error">{error}</p>}
      {loading && <p className="intake-hint">זה יכול לקחת כמה דקות.</p>}
      {!isIntakeComplete(goal, intake) && <p className="intake-hint">{missingHint(goal, intake)}</p>}

      {matches.length > 0 ? (
        <section aria-label="קורסים מוכנים">
          <p role="status"><b>כבר יש קורס מוכן שאולי מתאים לך.</b> אפשר ללמוד אותו בלי לשלם על בנייה, או לבנות חדש.</p>
          <CatalogCards courses={matches} />
          <button className="btn btn-ghost" disabled={loading} onClick={build}>לבנות קורס חדש בכל זאת</button>
        </section>
      ) : (
        <button
          className="btn btn-primary"
          disabled={!hasApiKey || loading || checking || !isIntakeComplete(goal, intake)}
          onClick={check}
        >
          {loading ? progress || "בונה..." : checking ? "בודק בקטלוג..." : "בנה מסלול"}
        </button>
      )}
    </div>
  );
}
