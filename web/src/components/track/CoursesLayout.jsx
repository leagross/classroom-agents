import { useState } from "react";
import { Link } from "react-router-dom";
import SettingsModal from "../SettingsModal";
import "./Courses.css";

/** The frame of the course platform: top bar, optional side navigation, content. */
export default function CoursesLayout({ sidebar, children }) {
  const [settingsOpen, setSettingsOpen] = useState(false);
  return (
    <div className="cp">
      <header className="cp-top">
        <Link to="/courses" className="cp-logo gradient-text">הקורסים שלי</Link>
        <div className="cp-spacer" />
        <Link to="/app" className="cp-link">כיתה חופשית</Link>
        <button className="settings-btn" title="מפתחות API" onClick={() => setSettingsOpen(true)}>🔑</button>
      </header>
      <div className={"cp-body" + (sidebar ? " with-side" : "")}>
        {sidebar && <aside className="cp-side">{sidebar}</aside>}
        <main className="cp-main">{children}</main>
      </div>
      <SettingsModal open={settingsOpen} onClose={() => setSettingsOpen(false)} onKeyChange={() => {}} />
    </div>
  );
}
