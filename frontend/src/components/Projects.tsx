import { useEffect, useState } from "react";
import { getSession, signOut } from "../api/auth";
import { getProject, listProjects, type Project } from "../api/projects";
import { Header } from "./Header";
import { ProjectFormDialog } from "./ProjectFormDialog";
import { ProjectActions } from "./ProjectActions";
import { ProjectDetail } from "./ProjectDetail";
import { ProjectLoading } from "./ProjectLoading";
import "./projects.css";

export function Projects({ projectId }: { projectId?: string }) {
  const [name, setName] = useState("");
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [detail, setDetail] = useState<Project | null>(null);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const user = await getSession(controller.signal);
        if (!user) {
          window.location.replace("/login");
          return;
        }
        setName(user.name);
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
  }, [projectId]);

  async function logout() {
    try {
      await signOut();
      window.location.replace("/login");
    } catch {
      setError("Couldn’t sign out. Please try again.");
    }
  }

  return (
    <div className="app-shell">
      <title>{(detail?.name || "Projects") + " — SpecPlan BOM"}</title>
      <Header>
        {name && (
          <div className="account-tools">
            <a className="exit-button" href="/boms">BOM history</a>
            <span className="identity">
              <span aria-hidden="true" className="avatar">
                {Array.from(name)[0]?.toLocaleUpperCase()}
              </span>
              {name}
            </span>
            <button className="exit-button" onClick={logout}>
              Sign out <span aria-hidden="true">↗</span>
            </button>
          </div>
        )}
      </Header>
      {error && (
        <p role="alert" className="notice">
          {error}{" "}
          <a className="underline" href="/projects">
            All projects
          </a>{" "}
          · <button onClick={() => window.location.reload()}>Retry</button>
        </p>
      )}
      {projectId ? (
        detail ? (
          <ProjectDetail project={detail} onSaved={setDetail} />
        ) : (
          !error && <ProjectLoading detail />
        )
      ) : (
        <main className="project-index">
          <section className="project-hero">
            <div>
              <h1>
                Your <em>projects.</em>
              </h1>
              <p>Manage floor plans and equipment estimates for each site.</p>
            </div>
            {projects && (
              <button className="submit" onClick={() => setAdding(true)}>
                ＋ Add project
              </button>
            )}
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
              <button onClick={() => setAdding(true)}>
                Create your first project →
              </button>
            </section>
          ) : (
            <ul className="project-grid">
              {projects.map((project) => (
                <li key={project.id}>
                  <a className="project-card" href={"/projects/" + project.id}>
                    <span className="folder-mark" aria-hidden="true" />
                    <h2>{project.name}</h2>
                    {project.site_address && <p>{project.site_address}</p>}
                    <footer>
                      <time dateTime={project.created_at}>
                        {new Date(project.created_at).toLocaleDateString(
                          undefined,
                          { dateStyle: "medium" },
                        )}
                      </time>
                      <span>Open project ↗</span>
                    </footer>
                  </a>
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
            window.location.assign("/projects/" + project.id)
          }
        />
      )}
    </div>
  );
}
