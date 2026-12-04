import { useRef, useState } from "react";
import type { Project } from "../api/projects";
import { ProjectActions } from "./ProjectActions";

export function ProjectDetail({
  project,
  onSaved,
}: {
  project: Project;
  onSaved: (project: Project) => void;
}) {
  const picker = useRef<HTMLInputElement>(null);
  const [message, setMessage] = useState("");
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
        <section className="project-panel">
          <h2>Floor plans</h2>
          <p>Select a PDF, JPG or PNG drawing for this site.</p>
          <input
            hidden
            type="file"
            accept=".pdf,.jpg,.jpeg,.png"
            ref={picker}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file)
                setMessage(
                  /\.(pdf|jpe?g|png)$/i.test(file.name)
                    ? file.name +
                        " selected locally. File storage is coming later."
                    : "Choose a PDF, JPG or PNG file.",
                );
            }}
          />
          <button className="submit" onClick={() => picker.current?.click()}>
            Upload floor plan ↑
          </button>
          <p role="status">{message}</p>
        </section>
      </main>
    </div>
  );
}
