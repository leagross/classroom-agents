import { useState } from "react";
import { youtubeId } from "../../lib/youtube";

/** A YouTube video played inside the unit. Nothing is requested from YouTube until the student
 *  presses play (no tracking and no weight on a page that may only be read), and a link to YouTube stays
 *  below it for videos whose owner does not allow playing them elsewhere. */
export default function VideoEmbed({ url, title }) {
  const id = youtubeId(url);
  const [playing, setPlaying] = useState(false);
  if (!id) return null;
  return (
    <div className="ve-wrap">
      <div className="ve">
        {playing ? (
          <iframe
            title={title}
            src={`https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0`}
            allow="autoplay; encrypted-media; fullscreen; picture-in-picture"
            allowFullScreen
            referrerPolicy="strict-origin-when-cross-origin"
          />
        ) : (
          <button type="button" className="ve-play" onClick={() => setPlaying(true)} aria-label={`נגן את הסרטון: ${title}`}>
            <span aria-hidden="true" className="ve-icon">▶</span>
            <span className="ve-title">{title}</span>
          </button>
        )}
      </div>
      <a className="text-link" href={url} target="_blank" rel="noreferrer noopener">לפתיחה ביוטיוב</a>
    </div>
  );
}
