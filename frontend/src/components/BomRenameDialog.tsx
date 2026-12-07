import { useForm } from "react-hook-form";
import { renameBom, type BomEntry } from "../api/boms";
import { Dialog } from "./ui/Dialog";

export function BomRenameDialog({ entry, onSaved, onClose }: {
  entry: BomEntry; onSaved: (entry: BomEntry) => void; onClose: () => void;
}) {
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } =
    useForm<{ name: string }>({ defaultValues: { name: entry.display_name ?? entry.filename } });
  const save = handleSubmit(async ({ name }) => {
    try { onSaved(await renameBom(entry.id, name)); }
    catch { setError("root", { message: "Couldn’t save this name. Please try again." }); }
  });
  return <Dialog title="Edit bill of materials" busy={isSubmitting} onClose={onClose}>
    <form onSubmit={save} noValidate>
      <label htmlFor="bom-name">Display name</label>
      <input id="bom-name" autoFocus required maxLength={255} aria-invalid={!!errors.name}
        aria-describedby="bom-name-error" {...register("name", {
          setValueAs: (value: string) => value.trim(), required: "Enter a display name.",
          maxLength: { value: 255, message: "Use up to 255 characters." },
        })} />
      <p id="bom-name-error" className="field-error">{errors.name?.message}</p>
      <p role="alert" className="field-error">{errors.root?.message}</p>
      <footer><button type="button" disabled={isSubmitting} onClick={onClose}>Cancel</button>
        <button className="submit" disabled={isSubmitting}>{isSubmitting ? "Saving…" : "Save changes"}</button></footer>
    </form>
  </Dialog>;
}
