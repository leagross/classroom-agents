import { useEffect, useState } from "react";
import { estimateTrackCost } from "../../lib/api/track";
import { formatRange } from "../../lib/usage";

/** What building and studying this track is expected to cost on the student's own key, as a range. */
export default function CostEstimate({ minutes, uploads }) {
  const [est, setEst] = useState(null);

  useEffect(() => {
    if (!minutes) { setEst(null); return undefined; }
    let current = true;
    estimateTrackCost(minutes, uploads).then((e) => current && setEst(e)).catch(() => current && setEst(null));
    return () => { current = false; };
  }, [minutes, uploads]);

  if (!est) return null;
  return (
    <div className="cost-estimate" role="note">
      <strong>הערכת עלות (על המפתח שלך)</strong>
      <ul>
        <li>בניית המסלול: {formatRange(est.build.low, est.build.high)}</li>
        <li>
          לימוד כל היחידות ({est.units.low}–{est.units.high} יחידות): {formatRange(est.study.low, est.study.high)}
          {" "}— נכתב רק כשפותחים יחידה
        </li>
      </ul>
      <p>
        זו הערכה גסה בלבד, לפי מחירון ברירת מחדל ולא לפי מדידה. לא כולל: {est.left_out.join(", ")}.
        אחרי הבנייה תראה את העלות האמיתית בעמוד הקורס.
      </p>
    </div>
  );
}
