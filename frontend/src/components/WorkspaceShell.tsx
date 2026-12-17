import {
  Link,
  NavLink,
  Outlet,
  useLocation,
  useMatch,
  useNavigate,
} from "react-router-dom";
import { useEffect, useState, useLayoutEffect, useRef } from "react";
import { resumeUploads } from "../api/floorPlanUploads";
import { getSession, signOut } from "../api/auth";
import { Header } from "./Header";
import { bomRoute } from "../bomRoute";
import { WorkspaceIcon } from "./WorkspaceIcon";
import "./workspace.css";

export function WorkspaceShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const project = useMatch("/projects/:id");
  const bomPage = useMatch("/boms/:id?");
  const projectId =
    project?.params.id ??
    (bomPage && new URLSearchParams(location.search).get("project"));
  const history = useMatch("/boms");
  const hasSidebar = Boolean(project || bomPage);
  const pane = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    pane.current?.scrollTo(0, 0);
  }, [location.key]);
  const [attempt, setAttempt] = useState(0);
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [leaving, setLeaving] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setError("");
    getSession(controller.signal)
      .then((user) => {
        if (controller.signal.aborted) return;
        if (user) {
          setName(user.name);
          void resumeUploads().catch(() =>
            setError(
              "Couldn?t restore pending uploads. Check browser storage and retry.",
            ),
          );
        } else navigate("/login", { replace: true });
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError("Couldn’t check your session.");
      });
    const expired = () => navigate("/login", { replace: true });
    window.addEventListener("session-expired", expired);
    return () => {
      controller.abort();
      window.removeEventListener("session-expired", expired);
    };
  }, [navigate, attempt]);

  async function logout() {
    setLeaving(true);
    try {
      await signOut();
      navigate("/login", { replace: true });
    } catch {
      setLeaving(false);
      setError("Couldn’t sign out. Please try again.");
    }
  }
  return (
    <div className="workspace-shell">
      <Header>
        <div className="account-tools">
          {name ? (
            <span className="identity">
              <span className="avatar" aria-hidden="true">
                {Array.from(name)[0]?.toLocaleUpperCase()}
              </span>
              {name}
            </span>
          ) : (
            <span className="identity" aria-hidden="true">
              <span className="avatar skeleton-line" />
              <span className="profile-placeholder skeleton-line" />
            </span>
          )}
          <button
            className="workspace-signout"
            disabled={!name || leaving}
            onClick={logout}
          >
            {leaving ? "Signing out…" : "Sign out"}
          </button>
        </div>
      </Header>
      <div
        className={`workspace-body${hasSidebar ? " with-sidebar" : ""}${project || history ? " in-project" : ""}`}
      >
        {hasSidebar && (
          <nav
            className="workspace-sidebar"
            aria-label={projectId ? "Project" : "Workspace"}
          >
            <Link className="back-link" to="/projects">
              <WorkspaceIcon name="back" />
              Back to projects
            </Link>
            {projectId && (
              <NavLink to={"/projects/" + encodeURIComponent(projectId)}>
                <WorkspaceIcon name="plan" />
                Generate
              </NavLink>
            )}
            {projectId && (
              <NavLink to={bomRoute(projectId)}>
                <WorkspaceIcon name="history" />
                BOMs
              </NavLink>
            )}
          </nav>
        )}
        <div ref={pane} className="workspace-page">
          {error && (
            <p role="alert" className="notice">
              {error}{" "}
              <button onClick={() => setAttempt((n) => n + 1)}>Retry</button>
            </p>
          )}
          {(name || !error) && <Outlet context={Boolean(name)} />}
        </div>
      </div>
    </div>
  );
}
