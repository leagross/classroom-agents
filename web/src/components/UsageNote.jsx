import { formatUsage } from "../lib/usage";

/** The student's own key pays for this, so show what it has cost so far. */
export default function UsageNote({ usage, label = "עלות עד כה" }) {
  const text = formatUsage(usage);
  if (!text) return null;
  return (
    <p className="usage-note" title="הערכה לפי מחירון ברירת מחדל ולפי הטוקנים שה-API דיווח. החיוב בפועל אצל Anthropic.">
      {label}: {text}
    </p>
  );
}
