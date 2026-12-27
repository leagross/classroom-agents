import { useState } from "react";
import { reportCourse } from "../../lib/api/track";

const REASONS = [
  ["wrong", "טעות בתוכן"],
  ["inappropriate", "תוכן לא הולם"],
  ["personal", "מכיל פרטים אישיים"],
  ["other", "אחר"],
];

export default function ReportCourse({ entryId, title }) {
  const [reason, setReason] = useState("wrong");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  async function send() {
    setBusy(true);
    setError("");
    try {
      await reportCourse(entryId, reason, note);
      setSent(true);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (sent) return <p role="status" className="cp-muted">תודה, הדיווח התקבל.</p>;
  return (
    <details className="cp-report">
      <summary aria-label={`דיווח על הקורס: ${title}`}>דיווח על תוכן</summary>
      <select aria-label="סיבת הדיווח" value={reason} onChange={(e) => setReason(e.target.value)}>
        {REASONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>
      <textarea dir="auto" rows={2} aria-label="פרטים" placeholder="פרטים (לא חובה)" maxLength={500}
        value={note} onChange={(e) => setNote(e.target.value)} />
      {error && <p role="alert" className="setup-error">{error}</p>}
      <button className="btn btn-ghost" onClick={send} disabled={busy}>שלח דיווח</button>
    </details>
  );
}
