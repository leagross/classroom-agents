import { formatBreakdown, formatUsage } from "../lib/usage";

/** The student's own key pays for this, so show what it has cost so far. */
export default function UsageNote({ usage, label = "עלות עד כה" }) {
  const text = formatUsage(usage);
  if (!text) return null;
  const rows = formatBreakdown(usage);
  const note = (
    <span className="usage-note" title="הערכה לפי מחירון ברירת מחדל ולפי הטוקנים שה-API דיווח. החיוב בפועל אצל Anthropic.">
      {label}: {text}
    </span>
  );
  if (!rows.length) return <p>{note}</p>;
  return (
    <details className="usage-details">
      <summary>{note}</summary>
      <ul>{rows.map((r) => <li key={r.kind}><b>{r.kind}</b>: {r.text}</li>)}</ul>
    </details>
  );
}
