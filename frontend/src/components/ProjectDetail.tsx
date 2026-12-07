import { useNavigate } from "react-router-dom";
import { FloorPlanPanel } from "./FloorPlanPanel";
import type { Project } from "../api/projects";
import { ProjectActions } from "./ProjectActions";
import { SiteAddress } from "./SiteAddress";

export function ProjectDetail({
  project,
  onSaved,
}: {
  project: Project;
  onSaved: (project: Project) => void;
}) {
  const navigate = useNavigate();
  return (
      <main id="plans" className="project-content">
        <header className="project-heading">
          <div className="heading-copy">
            <h1>{project.name}</h1>
            <p>Review the site drawing and generate a bill of materials.</p>
          </div>
          {project.site_address && <SiteAddress address={project.site_address} />}
          <ProjectActions
            settings
            project={project}
            onSaved={onSaved}
            onDeleted={() => navigate("/projects", { replace: true })}
          />
        </header>
        <FloorPlanPanel projectId={project.id} />
      </main>
  );
}
