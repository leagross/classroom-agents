import { useEffect, useState } from "react";
import Sidebar from "../components/Sidebar";
import SetupForm from "../components/SetupForm";
import SyllabusBuilder from "../components/SyllabusBuilder";
import { Link, useSearchParams } from "react-router-dom";
import SyllabusView from "../components/SyllabusView";
import ChatPanel from "../components/ChatPanel";
import SettingsModal from "../components/SettingsModal";
import DashboardModal from "../components/DashboardModal";
import AuthArea from "../components/AuthArea";
import { createSession, getSession } from "../lib/api/session";
import { getSyllabus } from "../lib/api/syllabus";
import { getStoredApiKey } from "../lib/api/apiKey";
import { saveRecentLesson } from "../lib/recentLessons";
import { sessionFromServer } from "../lib/session/shape";
import "./Classroom.css";

export default function Classroom() {
  const [session, setSession] = useState(null); // { id, topic, poolNames, history, syllabusId, ... }
  const [syllabus, setSyllabus] = useState(null); // { id, topic, lessons } — the outline list view
  const [entryMode, setEntryMode] = useState("single"); // "single" | "syllabus" — only matters with no session/syllabus
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [dashboardOpen, setDashboardOpen] = useState(false);
  const [hasKey, setHasKey] = useState(!!getStoredApiKey());
  const [sidebarRefresh, setSidebarRefresh] = useState(0);

  // /app?lesson=<id>&back=<unit page> — how a course unit opens its lesson here.
  const [params] = useSearchParams();
  const requested = params.get("lesson");
  const back = params.get("back");
  // Only a path inside the courses: never follow an arbitrary address from the URL.
  const backTo = back?.startsWith("/courses/") && session?.id === requested ? back : null;

  useEffect(() => {
    if (requested) handleSelectLesson(requested);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requested]);

  function bumpSidebar() {
    setSidebarRefresh((n) => n + 1);
  }

  async function handleStart(topic, poolKeys, plan) {
    try {
      const data = await createSession(topic, poolKeys, plan);
      saveRecentLesson(data.session_id, data.topic, data.pool.map((a) => a.name));
      setSession(sessionFromServer(data));
      bumpSidebar();
    } catch (e) {
      alert(e.message || "בחר בדיוק 2 תלמידים, או אל תבחר כלל (בחירה אוטומטית).");
    }
  }

  async function handleSelectLesson(id) {
    try {
      const data = await getSession(id);
      saveRecentLesson(data.session_id, data.topic, data.pool.map((a) => a.name));
      setSession(sessionFromServer(data));
      setSyllabus(null);
      bumpSidebar();
    } catch (e) {
      alert("לא הצלחתי לטעון את השיעור הזה (אולי נמחק עם ריסטרט שרת בלי DB מחובר).");
    }
  }

  /** Used by SyllabusView both for starting a fresh lesson and resuming one. */
  function handleSyllabusSessionStart(data) {
    saveRecentLesson(data.session_id, data.topic, data.pool.map((a) => a.name));
    setSession(sessionFromServer(data));
    setSyllabus(null);
    bumpSidebar();
  }

  async function handleHome() {
    const syllabusId = session?.syllabusId;
    setSession(null);
    if (syllabusId) {
      try {
        setSyllabus(await getSyllabus(syllabusId));
      } catch (e) {
        setSyllabus(null);
      }
    }
    bumpSidebar();
  }

  function handleApiKeyError(detail) {
    alert(detail);
    setSettingsOpen(true);
  }

  return (
    <div className="classroom-layout">
      <Sidebar
        activeSessionId={session?.id}
        onNewLesson={() => { setSession(null); setSyllabus(null); bumpSidebar(); }}
        onSelectLesson={handleSelectLesson}
        refreshKey={sidebarRefresh}
      />

      <div className="classroom-main">
        <div className="classroom-topbar">
          <button className="settings-btn" title="מפתח API אישי" onClick={() => setSettingsOpen(true)}>🔑</button>
          <button className="settings-btn" title="ההתקדמות שלי" onClick={() => setDashboardOpen(true)}>📊</button>
          {backTo && <Link className="btn btn-ghost" to={backTo}>→ חזרה ליחידה</Link>}
          <div className="spacer" />
          <AuthArea refreshKey={sidebarRefresh} />
        </div>

        <div className="classroom-content">
          {session ? (
            <ChatPanel
              key={session.id}
              sessionId={session.id}
              topic={session.topic}
              poolNames={session.poolNames}
              initialHistory={session.history}
              plan={session.plan}
              initialActivityIndex={session.activityIndex}
              initialAwaitingUser={session.awaitingUser}
              onHome={handleHome}
              onApiKeyError={handleApiKeyError}
            />
          ) : syllabus ? (
            <SyllabusView
              syllabus={syllabus}
              onBack={() => setSyllabus(null)}
              onSessionStart={handleSyllabusSessionStart}
            />
          ) : (
            <div className="entry-screen">
              <div className="entry-mode-choice">
                <button
                  className={"entry-mode-btn" + (entryMode === "single" ? " selected" : "")}
                  onClick={() => setEntryMode("single")}
                >שיעור בודד</button>
                <button
                  className={"entry-mode-btn" + (entryMode === "syllabus" ? " selected" : "")}
                  onClick={() => setEntryMode("syllabus")}
                >סילבוס (כמה שיעורים)</button>
                <Link className="entry-mode-btn" to="/courses">מסלול (כמה קורסים) ←</Link>
              </div>
              {entryMode === "single" ? (
                <SetupForm hasApiKey={hasKey} onOpenSettings={() => setSettingsOpen(true)} onStart={handleStart} />
              ) : (
                <SyllabusBuilder
                  hasApiKey={hasKey}
                  onOpenSettings={() => setSettingsOpen(true)}
                  onSyllabusReady={(syl) => setSyllabus(syl)}
                />
              )}
            </div>
          )}
        </div>
      </div>

      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        onKeyChange={() => setHasKey(!!getStoredApiKey())}
      />
      <DashboardModal open={dashboardOpen} onClose={() => setDashboardOpen(false)} />
    </div>
  );
}
