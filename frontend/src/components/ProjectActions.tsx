import { useEffect, useRef, useState } from "react";
import { deleteProject, type Project } from "../api/projects";
import { ProjectFormDialog } from "./ProjectFormDialog";
import { ConfirmDialog } from "./ui/ConfirmDialog";

type Props = {
  project: Project;
  settings?: boolean;
  onSaved: (project: Project) => void;
  onDeleted: (id: string) => void;
};

export function ProjectActions({ project, settings, onSaved, onDeleted }: Props) {
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const container = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    function dismiss(event: PointerEvent) {
      if (!container.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [open]);

  function closeEditor() {
    setEditing(false);
    trigger.current?.focus();
  }

  return <div className="project-actions" ref={container}
    onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}
    onKeyDown={e => { if (open && e.key === "Escape") { setOpen(false); trigger.current?.focus(); } }}>
    <button ref={trigger} className="action-trigger" aria-label={`${settings ? "Settings" : "More actions"} for ${project.name}`}
      aria-expanded={open} onClick={() => setOpen(!open)}>
      <span aria-hidden="true">{settings ? "⚙" : "•••"}</span>
    </button>
    {open && <div className="project-options">
      <button onClick={() => { setOpen(false); setEditing(true); }}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 5 4 4M4 20l4-1L20 7a2.8 2.8 0 0 0-4-4L4 15z"/></svg>
        Edit project
      </button>
      <button className="delete-action" onClick={() => { setOpen(false); setConfirming(true); }}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/></svg>
        Delete project
      </button>
    </div>}
    {editing && <ProjectFormDialog project={project} onClose={closeEditor}
      onSaved={updated => { onSaved(updated); closeEditor(); }} />}
    {confirming && <ConfirmDialog destructive title="Delete project?"
      description={`“${project.name}” will be permanently removed. This action cannot be undone.`}
      confirmLabel="Delete project" pendingLabel="Deleting…" failureMessage="Couldn’t delete the project. Please try again."
      onClose={() => { setConfirming(false); trigger.current?.focus(); }}
      onConfirm={async () => { await deleteProject(project.id); onDeleted(project.id); }} />}
  </div>;
}
