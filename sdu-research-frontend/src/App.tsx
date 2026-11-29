import { BrowserRouter, Navigate, Route, Routes, Outlet } from "react-router";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import RegisterPage from "./pages/RegisterPage";
import LoginPage from "./pages/LoginPage";
import InterestsPage from "./pages/InterestsPage";
import HomePage from "./pages/HomePage";
import MatchesPage from "./pages/MatchesPage";
import ProfilePage from "./pages/ProfilePage";
import ResearchersPage from "./pages/ResearchersPage";
import CollaborationRequestsPage from "./pages/CollaborationRequestsPage";
import RecommendationHistoryPage from "./pages/RecommendationHistoryPage";
import AcademicRefreshPage from "./pages/AcademicRefreshPage";
import "./styles/stories.css";
import "./styles/auth.css";
import "./styles/interests.css";
import "./styles/home.css";
import "./styles/matches.css";
import "./styles/shared.css";
function Gate({ onboarding = false }: { onboarding?: boolean }) {
  const { user, loading, error } = useAuth();
  if (loading) return <p className="page-status">Loading your profile…</p>;
  if (error)
    return (
      <div className="page-status" role="alert">
        {error} <button onClick={() => window.location.reload()}>Retry</button>
      </div>
    );
  if (!user) return <Navigate to="/login" replace />;
  if (!onboarding && !user.onboarding_completed)
    return <Navigate to="/interests" replace />;
  return <Outlet />;
}
function AdminPage() {
  const { user } = useAuth();
  return user?.is_admin ? <AcademicRefreshPage /> : <Navigate to="/" replace />;
}
function Guest() {
  const { user, loading } = useAuth();
  if (loading) return <p className="page-status">Loading…</p>;
  return user ? (
    <Navigate to={user.onboarding_completed ? "/" : "/interests"} replace />
  ) : (
    <Outlet />
  );
}
export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route element={<Guest />}>
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/login" element={<LoginPage />} />
          </Route>
          <Route element={<Gate onboarding />}>
            <Route path="/interests" element={<InterestsPage />} />
          </Route>
          <Route element={<Gate />}>
            <Route path="/" element={<HomePage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/publications" element={<ProfilePage publicationsOnly />} />
            <Route path="/matches" element={<MatchesPage />} />
            <Route path="/researchers" element={<ResearchersPage />} />
            <Route path="/researchers/:id" element={<ResearchersPage />} />
            <Route path="/requests" element={<CollaborationRequestsPage />} />
            <Route path="/history" element={<RecommendationHistoryPage />} />
            <Route path="/admin/refresh" element={<AdminPage />} />
            <Route path="/connections" element={<ResearchersPage saved />} />
          </Route>
          <Route path="*" element={<main className="page-status"><h1>Page not found</h1><a href="/">Return to Discover</a></main>} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
