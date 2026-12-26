import { NavLink, Outlet } from "react-router-dom";

import { AutopilotCard } from "./AutopilotCard";
import { AutopilotBar } from "./AutopilotBar";
import { useActionCount } from "./ActionCount";
import { TaskProgress } from "./TaskProgress";
import { Wordmark } from "./Wordmark";

const LINKS = [
  { to: "/", label: "Today", end: true },
  { to: "/action-center", label: "Action Center", end: false },
  { to: "/analytics", label: "Analytics", end: false },
  { to: "/jobs", label: "Jobs", end: false },
  { to: "/applications", label: "Applications", end: false },
  { to: "/answers", label: "Answer bank", end: false },
  { to: "/usage", label: "Usage", end: false },
];

export function Layout() {
  const { count } = useActionCount();
  return (
    <div className="shell">
      <aside className="sidebar">
        <Wordmark />
        <nav aria-label="Main">
          {LINKS.map((link) => (
            <NavLink key={link.to} to={link.to} end={link.end} className="nav-link">
              {link.label}
              {link.to === "/action-center" && count > 0 && (
                <span className="count" aria-label={`${count} waiting`}>{count}</span>
              )}
            </NavLink>
          ))}
        </nav>
        <AutopilotCard />
      </aside>
      <main className="content">
        <AutopilotBar />
        <TaskProgress />
        <Outlet />
      </main>
    </div>
  );
}
