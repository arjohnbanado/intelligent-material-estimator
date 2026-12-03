import { BrandPanel } from "./components/BrandPanel";
import { AccountForm } from "./components/AccountForm";

export default function App() {
  const isLogin = ["/login", "/login/"].includes(window.location.pathname);
  return (
    <div className="app-shell">
      <title>
        {isLogin ? "Sign in — SpecPlan BOM" : "Create Account — SpecPlan BOM"}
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
        <AccountForm mode={isLogin ? "login" : "register"} />
        <BrandPanel />
      </main>
    </div>
  );
}
