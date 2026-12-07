import { createBrowserRouter, Navigate, RouterProvider, useLocation, useNavigate, useOutletContext, useParams } from "react-router-dom";
import { useEffect, useState } from "react";
import { getSession } from "./api/auth";
import { BrandPanel } from "./components/BrandPanel";
import { AccountForm } from "./components/AccountForm";
import { Projects } from "./components/Projects";
import { Header } from "./components/Header";
import { BomPage } from "./components/BomPage";
import { WorkspaceShell } from "./components/WorkspaceShell";

function AccountPage({ isSignup }: { isSignup: boolean }) {
  const navigate = useNavigate();
  const [attempt, setAttempt] = useState(0);
  const [status, setStatus] = useState<"checking" | "guest" | "error">("checking");

  useEffect(() => {
    const controller = new AbortController();
    async function checkSession() {
      setStatus("checking");
      try {
        const user = await getSession(controller.signal);
        if (controller.signal.aborted) return;
        if (user) navigate("/projects", { replace: true });
        else setStatus("guest");
      } catch {
        if (!controller.signal.aborted) setStatus("error");
      }
    }
    function onPageShow(event: PageTransitionEvent) {
      if (event.persisted) void checkSession();
    }
    void checkSession();
    window.addEventListener("pageshow", onPageShow);
    return () => {
      controller.abort();
      window.removeEventListener("pageshow", onPageShow);
    };
  }, [navigate, attempt]);

  return (
    <main className="registration-layout">
      {status === "guest" ? <AccountForm key={String(isSignup)} mode={isSignup ? "register" : "login"} /> : (
        <div className="signup">
          <p role="status">{status === "error" ? "Couldn’t check your session." : "Checking your session…"}</p>
          {status === "error" && <button className="submit" onClick={() => setAttempt(n => n + 1)}>Try again</button>}
        </div>
      )}
      <BrandPanel />
    </main>
  );
}

function AccountRoute({ signup = false }: { signup?: boolean }) {
  return <div className="app-shell">
    <title>{signup ? "Create Account — SpecPlan BOM" : "Sign in — SpecPlan BOM"}</title>
    <Header /><AccountPage isSignup={signup} />
  </div>;
}

function ProjectRoute() {
  const { id } = useParams();
  const location = useLocation();
  return <Projects key={location.key} projectId={id} sessionReady={useOutletContext<boolean>()} />;
}

function BomRoute() {
  const { id } = useParams();
  const location = useLocation();
  return <BomPage key={location.key} id={id} sessionReady={useOutletContext<boolean>()} />;
}

const router = createBrowserRouter([
  { path: "/", element: <AccountRoute /> },
  { path: "/login", element: <AccountRoute /> },
  { path: "/signup", element: <AccountRoute signup /> },
  { path: "/workspace", element: <Navigate to="/projects" replace /> },
  { element: <WorkspaceShell />, children: [
    { path: "/projects/:id?", element: <ProjectRoute /> },
    { path: "/boms/:id?", element: <BomRoute /> },
  ] },
  { path: "*", element: <Navigate to="/login" replace /> },
]);

export default function App() {
  return <RouterProvider router={router} />;
}
