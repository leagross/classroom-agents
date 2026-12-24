/** A progress bar a screen reader can read ("מתוך 3 הושלמו 1"), not just a coloured strip. */
export default function Progress({ done, total, className = "cp-progress", label = "התקדמות" }) {
  const pct = total ? Math.round((100 * done) / total) : 0;
  return (
    <div className={className} role="progressbar" aria-label={label}
      aria-valuemin={0} aria-valuemax={total} aria-valuenow={done}
      aria-valuetext={`${done} מתוך ${total} יחידות`}>
      <span style={{ width: `${pct}%` }} />
    </div>
  );
}
