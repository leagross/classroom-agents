import { BrowserRouter, Routes, Route } from "react-router-dom";
import Landing from "./pages/Landing";
import Pricing from "./pages/Pricing";
import Classroom from "./pages/Classroom";
import CoursesHome from "./pages/courses/CoursesHome";
import AdminCatalogPage from "./pages/courses/AdminCatalogPage";
import CatalogPage from "./pages/courses/CatalogPage";
import NewTrack from "./pages/courses/NewTrack";
import TrackPlan from "./pages/courses/TrackPlan";
import CourseHome from "./pages/courses/CourseHome";
import UnitPage from "./pages/courses/UnitPage";
import ProjectPage from "./pages/courses/ProjectPage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/pricing" element={<Pricing />} />
        <Route path="/app" element={<Classroom />} />
        <Route path="/courses" element={<CoursesHome />} />
        <Route path="/courses/new" element={<NewTrack />} />
        <Route path="/courses/catalog" element={<CatalogPage />} />
        <Route path="/courses/admin" element={<AdminCatalogPage />} />
        <Route path="/courses/:id" element={<CourseHome />} />
        <Route path="/courses/:id/plan" element={<TrackPlan />} />
        <Route path="/courses/:id/unit/:unitId" element={<UnitPage />} />
        <Route path="/courses/:id/project" element={<ProjectPage />} />
      </Routes>
    </BrowserRouter>
  );
}
