import { useEffect, useState } from "react";
import { listCatalog } from "../../lib/api/track";
import { searchCatalog } from "../../lib/catalog";
import CatalogCards from "./CatalogCards";

/** While a goal is being typed: ready courses that may save building one. */
export default function CatalogSuggestions({ goal }) {
  const [courses, setCourses] = useState([]);

  useEffect(() => {
    // Only a suggestion: if the catalog can't be read, building still works.
    listCatalog().then((r) => setCourses(r.courses)).catch(() => {});
  }, []);

  const found = goal.trim().length >= 3 ? searchCatalog(courses, goal).slice(0, 3) : [];
  if (!found.length) return null;
  return (
    <section aria-label="קורסים מוכנים">
      <p><b>כבר יש קורס מוכן שאולי מתאים לך</b>, בלי לשלם על בנייה:</p>
      <CatalogCards courses={found} />
    </section>
  );
}
