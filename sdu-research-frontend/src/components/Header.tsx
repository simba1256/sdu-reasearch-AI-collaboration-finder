import { NavLink } from "react-router";
import { useAuth } from "../auth/AuthContext";
export default function Header() {
  const { user, logout } = useAuth();
  return (
    <header className="site-header">
      <NavLink to="/" className="site-logo">
        <span className="site-logo-mark">S</span>
        <span>SDU / RESEARCH</span>
      </NavLink>
      <nav className="site-nav" aria-label="Main navigation">
        <NavLink to="/">Discover</NavLink>
        <NavLink to="/matches">Matches</NavLink>
        <NavLink to="/researchers">Researchers</NavLink>
        <NavLink to="/connections">Saved</NavLink>
        <NavLink to="/requests">Requests</NavLink>
        {user?.is_admin && <NavLink to="/admin/refresh">Refresh publications</NavLink>}
      </nav>
      <div className="site-user">
        <NavLink className="account-profile" to="/profile" title="My profile">
          <span className="account-initials" aria-hidden="true">{user?.full_name.trim().split(/\s+/).slice(0, 2).map(part => part[0]).join("").toUpperCase()}</span>
          <span className="account-name">{user?.full_name || "My profile"}</span>
        </NavLink>
        <button onClick={logout}>Sign out</button>
      </div>
    </header>
  );
}
