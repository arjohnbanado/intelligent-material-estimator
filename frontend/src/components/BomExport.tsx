import { useRef, useState } from "react";
import { downloadBom, type BomEntry } from "../api/boms";
import { ActionOptions } from "./ui/ActionOptions";
import { WorkspaceIcon } from "./WorkspaceIcon";

export function BomExport({ entry }: { entry: BomEntry }) {
  const trigger = useRef<HTMLButtonElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function download(format: "pdf" | "png") {
    setError("");
    setBusy(true);
    try {
      await downloadBom(entry, format);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Couldn’t export this report. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return <div className="bom-export">
    <ActionOptions label={busy ? "Preparing export" : "Export bill of materials"} buttonText={busy ? "Preparing…" : "Export"}
      icon="▾" trigger={trigger} disabled={busy}>
      {close => (["pdf", "png"] as const).map(format =>
        <button type="button" key={format} onClick={() => { close(); void download(format); }}>
          <WorkspaceIcon name={format === "pdf" ? "document" : "image"} />
          {format === "pdf" ? "PDF document" : "PNG image"}
        </button>)}
    </ActionOptions>
    {error && <small role="alert">{error}</small>}
  </div>;
}
