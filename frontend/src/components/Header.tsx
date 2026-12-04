import type { ReactNode } from "react";

export function Header({ children }: { children?: ReactNode }) {
  return (
    <header className="masthead flex flex-wrap items-center justify-between gap-4">
      <div className="wordmark">
        <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
        SpecPlan <span className="brand-suffix">BOM</span>
      </div>
      {children}
    </header>
  );
}
