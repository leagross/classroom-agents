import { useCallback, useEffect, useState } from "react";
import { getTrack } from "../lib/api/track";
import { rememberTrack } from "../lib/recentTracks";

/** Loads one track from the server, so every page can be opened directly
 *  or after a refresh. `reload` re-reads it (progress changes as you study). */
export default function useTrackRecord(id) {
  const [record, setRecord] = useState(null);
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    try {
      const r = await getTrack(id);
      setRecord(r);
      rememberTrack(id);
      return r;
    } catch (e) {
      setError(e.message);
      return null;
    }
  }, [id]);

  useEffect(() => { setRecord(null); setError(""); reload(); }, [reload]);

  return { record, setRecord, error, reload };
}
