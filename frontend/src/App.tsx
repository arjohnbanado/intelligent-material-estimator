import { useEffect, useState } from "react";
import { getSession } from "./api/auth";
import { BrandPanel } from "./components/BrandPanel";
import { AccountForm } from "./components/AccountForm";
import { Projects } from "./components/Projects";
import { Header } from "./components/Header";
import { BomPage } from "./components/BomPage";

function AccountPage({ isSignup }: { isSignup: boolean }) {
  const [status, setStatus] = useState<"checking" | "guest" | "error">("checking");

  useEffect(() => {
    const controller = new AbortController();
    async function checkSession() {
      setStatus("checking");
      try {
        const user = await getSession(controller.signal);
        if (controller.signal.aborted) return;
        if (user) window.location.replace("/projects");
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
  }, []);

  return (
    <main className="registration-layout">
      {status === "guest" ? <AccountForm mode={isSignup ? "register" : "login"} /> : (
        <div className="signup">
          <p role="status">{status === "error" ? "Couldn’t check your session." : "Checking your session…"}</p>
          {status === "error" && <button className="submit" onClick={() => window.location.reload()}>Try again</button>}
        </div>
      )}
      <BrandPanel />
    </main>
  );
}

export default function App() {
  const isSignup = ["/signup", "/signup/"].includes(window.location.pathname);
  const path = window.location.pathname.replace(/\/$/, "");
  useEffect(() => {
    if (path === "/workspace") window.location.replace("/projects");
  }, [path]);
  if (path === "/workspace") return null;
  if (path === "/boms") return <BomPage />;
  const bomRoute = path.match(/^\/boms\/([^/]+)$/);
  if (bomRoute) return <BomPage id={bomRoute[1]} />;
  if (path === "/projects") return <Projects />;
  const projectRoute = path.match(/^\/projects\/([^/]+)$/);
  if (projectRoute) return <Projects projectId={projectRoute[1]} />;
  return (
    <div className="app-shell">
      <title>
        {`${isSignup ? "Create Account" : "Sign in"} — SpecPlan BOM`}
      </title>
      <Header />
      <AccountPage isSignup={isSignup} />
    </div>
  );
}
