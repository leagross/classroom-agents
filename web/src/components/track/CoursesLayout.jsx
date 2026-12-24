import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import SettingsModal from "../SettingsModal";
import "./Courses.css";

let firstLoad = true;

/** The frame of the course platform: top bar, optional side navigation, content. */
export default function CoursesLayout({ sidebar, children }) {
  const [settingsOpen, setSettingsOpen] = useState(false);
  const main = useRef(null);
  const { pathname } = useLocation();

  // In a single-page app a link click does not reload anything, so a screen
  // reader would stay silent. Moving focus to the new page's content makes it
  // read it (the heading comes first). Every page renders its own layout, so
  // this runs on each navigation; the very first load is left alone, or the
  // "skip to content" link would never be the first stop.
  useEffect(() => {
    if (firstLoad) { firstLoad = false; return; }
    main.current?.focus({ preventScroll: true });
  }, [pathname]);

  return (
    <div className="cp">
      <a className="skip-link" href="#cp-main" onClick={(e) => { e.preventDefault(); main.current?.focus(); }}>דלג לתוכן</a>
      <header className="cp-top">
        <Link to="/courses" className="cp-logo gradient-text">הקורסים שלי</Link>
        <div className="cp-spacer" />
        <Link to="/app" className="cp-link">כיתה חופשית</Link>
        <button className="settings-btn" title="מפתחות API" aria-label="מפתחות API" onClick={() => setSettingsOpen(true)}>
          <span aria-hidden="true">🔑</span>
        </button>
      </header>
      <div className={"cp-body" + (sidebar ? " with-side" : "")}>
        {sidebar && <aside className="cp-side" aria-label="מבנה הקורס">{sidebar}</aside>}
        <main id="cp-main" ref={main} tabIndex={-1} className="cp-main">{children}</main>
      </div>
      <SettingsModal open={settingsOpen} onClose={() => setSettingsOpen(false)} onKeyChange={() => {}} />
    </div>
  );
}
