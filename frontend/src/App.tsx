import { BrandPanel } from "./components/BrandPanel";
import { AccountForm } from "./components/AccountForm";

export default function App() {
  const isSignup = ["/signup", "/signup/"].includes(window.location.pathname);
  return (
    <div className="app-shell">
      <title>
        {isSignup ? "Create Account — SpecPlan BOM" : "Sign in — SpecPlan BOM"}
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
      <main className="registration-layout">
        <AccountForm mode={isSignup ? "register" : "login"} />
        <BrandPanel />
      </main>
    </div>
  );
}
