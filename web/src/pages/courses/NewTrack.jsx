import { useNavigate } from "react-router-dom";
import usePageTitle from "../../hooks/usePageTitle";
import CoursesLayout from "../../components/track/CoursesLayout";
import TrackBuilder from "../../components/track/TrackBuilder";
import { getStoredApiKey } from "../../lib/api/apiKey";
import { rememberTrack } from "../../lib/recentTracks";

export default function NewTrack() {
  usePageTitle("מסלול חדש");
  const navigate = useNavigate();
  return (
    <CoursesLayout>
      <TrackBuilder
        hasApiKey={!!getStoredApiKey()}
        onOpenSettings={() => alert("צריך להזין מפתח Anthropic דרך כפתור 🔑 למעלה")}
        onDrafted={(record, notice) => { rememberTrack(record.id); navigate(`/courses/${record.id}/plan`, { state: { notice } }); }}
      />
    </CoursesLayout>
  );
}
