import { BrandPanel } from "./components/BrandPanel";
import { AccountForm } from "./components/AccountForm";
import { Workspace } from "./components/Workspace";

export default function App() {
  const isSignup = ["/signup", "/signup/"].includes(window.location.pathname);
  const isWorkspace = ["/workspace", "/workspace/"].includes(window.location.pathname);
  return (
    <div className="app-shell">
      <title>
        {`${isWorkspace ? "Workspace" : isSignup ? "Create Account" : "Sign in"} — SpecPlan BOM`}
      </title>
      <header className="masthead">
        <div className="wordmark">
          <span className="brand-mark" aria-hidden="true">
            <i />
            <i />
            <i />
          </span>
          SpecPlan <span className="brand-suffix">BOM</span>
        </div>
      </header>
      {isWorkspace ? <Workspace /> : <main className="registration-layout">
        <AccountForm mode={isSignup ? "register" : "login"} />
        <BrandPanel />
      </main>}
    </div>
  );
}
