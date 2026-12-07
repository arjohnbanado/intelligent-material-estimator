type View = "projects" | "project" | "history" | "bom";

function Lines() {
  return <div className="loading-lines"><span className="skeleton-line loading-title" /><span className="skeleton-line loading-text" /></div>;
}

export function ProjectLoading({ view = "projects" }: { view?: View }) {
  return <div role="status" className={view === "project" ? "project-content" : undefined}>
    <span className="sr-only">Loading {view}…</span>
    {view === "project" ? <div aria-hidden="true">
      <div className="project-heading"><Lines /><span className="skeleton-line loading-icon" /></div>
      <section className="project-panel plan-panel"><h2>Floor plan</h2>
        <div className="drawing-prompt drawing-empty"><Lines /><span className="skeleton-line loading-button" /></div>
      </section>
    </div> : view === "bom" ? <div aria-hidden="true">
      <div className="bom-results">
        <section className="project-panel"><h2>Materials</h2><div className="loading-table">{[1,2,3].map(i => <span key={i} className="skeleton-line" />)}</div></section>
        <aside className="project-panel"><h2>AI summary</h2><Lines /></aside>
      </div>
      <section className="project-panel"><h2>Reference drawing</h2><div className="drawing-viewport" /></section>
    </div> : view === "projects" ? <div className="project-grid directory-grid" aria-hidden="true">
      {[1,2,3,4].map(i => <div className="project-card" key={i}>
        <div className="card-heading"><Lines /></div>
        <div className="card-site"><span className="skeleton-line loading-button" /></div>
        <footer className="card-links"><span className="loading-text skeleton-line" /></footer>
      </div>)}
    </div> : <div className="project-grid" aria-hidden="true">
      {[1,2,3,4].map(i => <div className="project-card loading-card" key={i}>
        <Lines /><footer><span className="skeleton-line loading-text" /></footer>
      </div>)}
    </div>}
  </div>;
}
