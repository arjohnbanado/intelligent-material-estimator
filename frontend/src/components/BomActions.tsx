import { useRef, useState } from "react";
import { deleteBom, type BomEntry } from "../api/boms";
import { ActionOptions } from "./ui/ActionOptions";
import { BomRenameDialog } from "./BomRenameDialog";
import { ConfirmDialog } from "./ui/ConfirmDialog";
import { WorkspaceIcon } from "./WorkspaceIcon";

type Props = {
  entry: BomEntry;
  onSaved: (entry: BomEntry) => void;
  onDeleted: (id: string) => void;
};

export function BomActions({ entry, onSaved, onDeleted }: Props) {
  const trigger = useRef<HTMLButtonElement>(null);
  const [dialog, setDialog] = useState<"edit" | "delete" | null>(null);
  const name = entry.display_name ?? entry.filename;
  function closeDialog() {
    setDialog(null);
    trigger.current?.focus();
  }
  return (
    <>
      <ActionOptions trigger={trigger} label={`More actions for ${name}`}>
        {(close) => (
          <>
            <button
              onClick={() => {
                close();
                setDialog("edit");
              }}
            >
              <WorkspaceIcon name="edit" />
              Edit
            </button>
            <button
              className="delete-action"
              onClick={() => {
                close();
                setDialog("delete");
              }}
            >
              <WorkspaceIcon name="delete" />
              Delete
            </button>
          </>
        )}
      </ActionOptions>
      {dialog === "edit" && (
        <BomRenameDialog
          entry={entry}
          onClose={closeDialog}
          onSaved={(updated) => {
            onSaved(updated);
            closeDialog();
          }}
        />
      )}
      {dialog === "delete" && (
        <ConfirmDialog
          destructive
          title="Delete bill of materials?"
          description={`“${name}”, its material list, and its archived drawing will be permanently deleted.`}
          confirmLabel="Delete"
          pendingLabel="Deleting…"
          failureMessage="Couldn’t delete this record. Please try again."
          onClose={closeDialog}
          onConfirm={async () => {
            await deleteBom(entry.id);
            onDeleted(entry.id);
          }}
        />
      )}
    </>
  );
}
