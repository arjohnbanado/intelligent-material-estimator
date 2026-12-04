export function ProjectLoading({ detail = false }: { detail?: boolean }) {
  return (
    <div role="status">
      <span className="sr-only">
        {detail ? "Loading project…" : "Loading projects…"}
      </span>
      <div
        className={detail ? "project-layout" : "project-grid"}
        aria-hidden="true"
      >
        {detail && <div className="loading-nav skeleton-line" />}
        {Array.from({ length: detail ? 1 : 4 }, (_, index) => (
          <div className="project-card loading-card" key={index}>
            <span className="skeleton-line loading-icon" />
            <span className="skeleton-line loading-title" />
            <span className="skeleton-line loading-text" />
          </div>
        ))}
      </div>
    </div>
  );
}
