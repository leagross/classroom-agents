/** How a track's parts are shown. Kept apart from the components so a new
 *  component kind is one line here. */
export const KIND = {
  reading: { label: "קריאה", icon: "📖" },
  watching: { label: "צפייה", icon: "▶️" },
  quiz: { label: "בוחן", icon: "✏️" },
  mini_project: { label: "פרויקטון", icon: "🛠️" },
  discussion: { label: "דיון", icon: "💬" },
};

export function formatMinutes(m) {
  if (m < 60) return `${m} דק׳`;
  const h = Math.floor(m / 60);
  const r = m % 60;
  return r ? `${h} שע׳ ${r} דק׳` : `${h} שע׳`;
}
