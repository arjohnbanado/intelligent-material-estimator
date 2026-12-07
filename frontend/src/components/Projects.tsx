import { DisplayDate } from "./DisplayDate";
import { Link, useNavigate } from "react-router-dom";
import { useEffect, useState } from "react";
import { getProject, listProjects, type Project } from "../api/projects";
import { ProjectFormDialog } from "./ProjectFormDialog";
import { ProjectActions } from "./ProjectActions";
import { ProjectDetail } from "./ProjectDetail";
import { ProjectLoading } from "./ProjectLoading";
import { SiteAddress } from "./SiteAddress";
import { WorkspaceIcon } from "./WorkspaceIcon";
import "./projects.css";

export function Projects({ projectId, sessionReady }: { projectId?: string; sessionReady: boolean }) {
  const navigate = useNavigate();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [detail, setDetail] = useState<Project | null>(null);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!sessionReady) return;
    const controller = new AbortController();
    async function load() {
      try {
        if (projectId)
          setDetail(await getProject(projectId, controller.signal));
        else setProjects(await listProjects(controller.signal));
      } catch {
        if (!controller.signal.aborted)
          setError(
            projectId
              ? "This project could not be opened."
              : "Couldn’t load your projects.",
          );
      }
    }
    void load();
    return () => controller.abort();
  }, [projectId, sessionReady]);


  return (
    <>
      <title>{(detail?.name || "Projects") + " — SpecPlan BOM"}</title>
      {error && (
        <p role="alert" className="notice">
          {error}{" "}
          <Link className="underline" to="/projects">
            All projects
          </Link>{" "}
          · <button onClick={() => navigate(".", { replace: true })}>Retry</button>
        </p>
      )}
      {projectId ? (
        detail ? (
          <ProjectDetail project={detail} onSaved={setDetail} />
        ) : (
          !error && <ProjectLoading view="project" />
        )
      ) : (
        <main className="project-index">
          <section className="project-hero project-directory">
            <div>
              <h1>
                Your <em>projects.</em>
                {projects && <span className="project-count" aria-label={projects.length + " projects"}>{projects.length}</span>}
              </h1>
              <p>Open a site to review its floor plan and estimate materials.</p>
            </div>
            <button className="submit" disabled={!projects} onClick={() => setAdding(true)}>
              ＋ Add project
            </button>
          </section>
          {projects === null ? (
            !error && <ProjectLoading />
          ) : projects.length === 0 ? (
            <section className="empty-projects">
              <span className="folder-mark" aria-hidden="true" />
              <h2>No projects yet</h2>
              <p>
                Create a project for your first site to start organizing its
                drawings.
              </p>
              <button className="submit" onClick={() => setAdding(true)}>
                Create your first project →
              </button>
            </section>
          ) : (
            <ul className="project-grid directory-grid">
              {projects.map((project) => (
                <li key={project.id}>
                  <Link className="project-card" to={"/projects/" + project.id}>
                    <div className="card-heading">
                      <h2>{project.name}</h2>
                    </div>
                    <div className="card-site"><SiteAddress address={project.site_address || "No address added"} /></div>
                    <footer className="card-links">
                      <DisplayDate label="Created" value={project.created_at} />
                      <span>Open project <WorkspaceIcon name="arrow" /></span>
                    </footer>
                  </Link>
                  <ProjectActions
                    project={project}
                    onSaved={(updated) =>
                      setProjects(
                        (items) =>
                          items?.map((item) =>
                            item.id === updated.id ? updated : item,
                          ) ?? null,
                      )
                    }
                    onDeleted={(id) =>
                      setProjects(
                        (items) =>
                          items?.filter((item) => item.id !== id) ?? null,
                      )
                    }
                  />
                </li>
              ))}
            </ul>
          )}
        </main>
      )}
      {adding && (
        <ProjectFormDialog
          onClose={() => setAdding(false)}
          onSaved={(project) =>
            navigate("/projects/" + project.id)
          }
        />
      )}
    </>
  );
}
