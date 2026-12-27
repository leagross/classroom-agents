import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import CatalogCards from "../../components/track/CatalogCards";
import CoursesLayout from "../../components/track/CoursesLayout";
import usePageTitle from "../../hooks/usePageTitle";
import { listCatalog } from "../../lib/api/track";
import { searchCatalog } from "../../lib/catalog";

export default function CatalogPage() {
  usePageTitle("קטלוג קורסים");
  const [courses, setCourses] = useState(null);
  const [query, setQuery] = useState("");
  const [admin, setAdmin] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    listCatalog().then((r) => { setCourses(r.courses); setAdmin(r.admin); }).catch((e) => setError(e.message));
  }, []);

  const found = courses && searchCatalog(courses, query);

  return (
    <CoursesLayout>
      <h1>קטלוג קורסים</h1>
      {admin && <p><Link to="/courses/admin">דיווחים לטיפול (מנהל)</Link></p>}
      <p className="cp-muted">
        קורסים שלומדים אחרים בנו ושיתפו. אין עלות להוסיף קורס, וחומר שכבר כתוב לא עולה טוקנים.
        דיונים, בדיקת הגשות ויחידות שעוד לא נכתבו כן עולים. התוכן לא נבדק על ידי אדם.
      </p>
      {error && <p role="alert" className="setup-error">{error}</p>}
      {courses === null && !error && <p className="cp-muted">טוען...</p>}
      {courses && courses.length === 0 && <p className="cp-muted">עוד אין קורסים בקטלוג.</p>}
      {courses && courses.length > 0 && (
        <>
          <input dir="auto" className="cp-search" aria-label="חיפוש בקטלוג" placeholder="חיפוש לפי נושא..."
            value={query} onChange={(e) => setQuery(e.target.value)} />
          {found.length ? <CatalogCards courses={found} /> : <p className="cp-muted">אין קורס מתאים.</p>}
        </>
      )}
    </CoursesLayout>
  );
}
