import { useRef, useState } from "react";
import { deleteProject, type Project } from "../api/projects";
import { ProjectFormDialog } from "./ProjectFormDialog";
import { ActionOptions } from "./ui/ActionOptions";
import { ConfirmDialog } from "./ui/ConfirmDialog";

type Props = {
  project: Project;
  settings?: boolean;
  onSaved: (project: Project) => void;
  onDeleted: (id: string) => void;
};

export function ProjectActions({ project, settings, onSaved, onDeleted }: Props) {
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);

  function closeEditor() {
    setEditing(false);
    trigger.current?.focus();
  }

  return <>
    <ActionOptions trigger={trigger} label={`${settings ? "Settings" : "More actions"} for ${project.name}`}
      icon={settings ? "⚙" : undefined}>
      {close => <>
      <button onClick={() => { close(); setEditing(true); }}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 5 4 4M4 20l4-1L20 7a2.8 2.8 0 0 0-4-4L4 15z"/></svg>
        Edit project
      </button>
      <button className="delete-action" onClick={() => { close(); setConfirming(true); }}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/></svg>
        Delete project
      </button>
      </>}
    </ActionOptions>
    {editing && <ProjectFormDialog project={project} onClose={closeEditor}
      onSaved={updated => { onSaved(updated); closeEditor(); }} />}
    {confirming && <ConfirmDialog destructive title="Delete project?"
      description={`“${project.name}” will be permanently removed. This action cannot be undone.`}
      confirmLabel="Delete project" pendingLabel="Deleting…" failureMessage="Couldn’t delete the project. Please try again."
      onClose={() => { setConfirming(false); trigger.current?.focus(); }}
      onConfirm={async () => { await deleteProject(project.id); onDeleted(project.id); }} />}
  </>;
}
