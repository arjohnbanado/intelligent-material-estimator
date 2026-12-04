import { Dialog } from "./ui/Dialog";
import { useForm } from "react-hook-form";
import { saveProject, type Project } from "../api/projects";

export function ProjectFormDialog({ project, onClose, onSaved }: {
  project?: Project; onClose: () => void; onSaved: (project: Project) => void;
}) {
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } =
    useForm<{ name: string; address: string }>({ defaultValues: { name: project?.name ?? "", address: project?.site_address ?? "" } });

  const save = handleSubmit(async ({ name, address }) => {
    try {
      onSaved(await saveProject(name, address, project?.id));
    } catch {
      setError("root", { message: "Couldn’t save the project. Please try again." });
    }
  });

  return <Dialog title={project ? "Edit project" : "New project"} busy={isSubmitting} onClose={onClose}>
    <form onSubmit={save} noValidate>
      <label htmlFor="project-name">Project name</label>
      <input id="project-name" autoFocus required maxLength={120} placeholder="e.g. Northgate offices"
        aria-invalid={!!errors.name} aria-describedby="name-error"
        {...register("name", { setValueAs: v => v.trim(), required: "Enter a project name.", maxLength: { value: 120, message: "Use up to 120 characters." } })} />
      <p id="name-error" className="field-error">{errors.name?.message}</p>
      <label htmlFor="site-address">Site address <small>(optional)</small></label>
      <input id="site-address" autoComplete="street-address" maxLength={255} placeholder="Street address, city"
        aria-invalid={!!errors.address} aria-describedby="address-error"
        {...register("address", { setValueAs: v => v.trim(), maxLength: { value: 255, message: "Use up to 255 characters." } })} />
      <p id="address-error" className="field-error">{errors.address?.message}</p>
      {errors.root && <p role="alert" className="field-error">{errors.root.message}</p>}
      <footer><button type="button" disabled={isSubmitting} onClick={onClose}>Cancel</button>
        <button className="submit" disabled={isSubmitting}>{isSubmitting ? "Saving…" : project ? "Save changes" : "Create project"}</button></footer>
    </form>
  </Dialog>;
}
