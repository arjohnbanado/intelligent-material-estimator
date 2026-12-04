import { FloorPlanPanel } from "./FloorPlanPanel";
import type { Project } from "../api/projects";
import { ProjectActions } from "./ProjectActions";

export function ProjectDetail({
  project,
  onSaved,
}: {
  project: Project;
  onSaved: (project: Project) => void;
}) {
  return (
    <div className="project-layout">
      <nav aria-label="Project navigation" className="project-nav">
        <a href="/projects">← All projects</a>
        <a href="#plans" aria-current="location">
          Floor plans
        </a>
      </nav>
      <main id="plans" className="project-content">
        <div className="project-heading">
          <h1>{project.name}</h1>
          <ProjectActions
            settings
            project={project}
            onSaved={onSaved}
            onDeleted={() => window.location.replace("/projects")}
          />
        </div>
        {project.site_address && <p>{project.site_address}</p>}
        <FloorPlanPanel projectId={project.id} />
      </main>
    </div>
  );
}
