import { useEffect, useState } from "react";
import { getStoredApiKey, setStoredApiKey, clearStoredApiKey } from "../lib/api/apiKey";
import { getYoutubeKey, setYoutubeKey, clearYoutubeKey } from "../lib/api/youtubeKey";
import Modal from "./Modal";

export default function SettingsModal({ open, onClose, onKeyChange }) {
  const [input, setInput] = useState(getStoredApiKey());
  const [ytInput, setYtInput] = useState(getYoutubeKey());

  useEffect(() => {
    if (open) { setInput(getStoredApiKey()); setYtInput(getYoutubeKey()); }
  }, [open]);

  function save() {
    const val = input.trim();
    if (val) setStoredApiKey(val);
    const yt = ytInput.trim();
    if (yt) setYoutubeKey(yt);
    onKeyChange();
    onClose();
  }

  function clear() {
    clearStoredApiKey();
    setInput("");
    onKeyChange();
  }

  function clearYt() {
    clearYoutubeKey();
    setYtInput("");
  }

  const hasKey = !!getStoredApiKey();
  const hasYt = !!getYoutubeKey();

  return (
    <Modal open={open} onClose={onClose} className="settings-modal" title="מפתח API אישי">
        <p>
          כדי להשתמש בשירות, כל משתמש מזין את מפתח ה-Anthropic (Claude) <b>שלו עצמו</b>.
          השרת <b>לא שומר</b> שום מפתח — הוא נשמר רק בדפדפן שלך (localStorage) ונשלח לשרת רק
          בזמן הקריאה עצמה, לשימוש חד-פעמי בלבד.
        </p>
        <p>אפשר לקבל מפתח ב-<a href="https://console.anthropic.com/settings/keys" target="_blank" rel="noopener">console.anthropic.com</a></p>
        <input type="password" placeholder="sk-ant-..." value={input} onChange={(e) => setInput(e.target.value)} />
        <div className="modal-row">
          <button className="btn btn-ghost" onClick={clear}>מחק מפתח Anthropic</button>
        </div>
        <hr />
        <p>
          <b>מפתח YouTube (לא חובה)</b> — לחיפוש סרטונים בבניית מסלול. נשמר רק בדפדפן שלך, והחיפוש נעשה
          ישירות מהדפדפן ל-Google, כך שהשרת של האתר אינו רואה אותו בכלל. מומלץ להגביל אותו ב-Google Cloud
          לאתר הזה (HTTP referrers) ול-YouTube Data API v3 בלבד.
        </p>
        <input type="password" placeholder="AIza..." value={ytInput} onChange={(e) => setYtInput(e.target.value)} />
        <div className="modal-row">
          <button className="btn btn-ghost" onClick={clearYt}>מחק מפתח YouTube</button>
        </div>
        <span className={"key-status " + (hasYt ? "set" : "unset")}>
          {hasYt ? "✓ מפתח YouTube מוגדר." : "בלי מפתח YouTube המסלול ייבנה בלי מקורות חיצוניים."}
        </span>
        <span className={"key-status " + (hasKey ? "set" : "unset")}>
          {hasKey ? "✓ מפתח מוגדר. אפשר להתחיל שיעור." : "נדרש מפתח כדי להתחיל שיעור."}
        </span>
        {/* One button at the end saves what is typed in either field: it used to sit under the first
            field only, so a key pasted in the YouTube field below had no Save next to it. */}
        <div className="modal-row">
          <button className="btn btn-primary" onClick={save}>שמור</button>
        </div>
    </Modal>
  );
}
