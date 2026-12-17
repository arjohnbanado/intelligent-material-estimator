import { useRef, useState } from "react";
import { downloadBom, type BomDetail, type BomFormat } from "../api/boms";
import { ActionOptions } from "./ui/ActionOptions";
import { WorkspaceIcon } from "./WorkspaceIcon";

const formats = [
  { format: "pdf", label: "PDF document", icon: "document" },
  { format: "png", label: "PNG image", icon: "image" },
  { format: "json", label: "Measurements (JSON)", icon: "document" },
] as const;

export function BomExport({ entry }: { entry: BomDetail }) {
  const trigger = useRef<HTMLButtonElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function download(format: BomFormat) {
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
      {close => formats.filter(({ format }) => format !== "json" || entry.has_measurements).map(({ format, icon, label }) =>
        <button type="button" key={format} onClick={() => { close(); void download(format); }}>
          <WorkspaceIcon name={icon} />
          {label}
        </button>)}
    </ActionOptions>
    {error && <small role="alert">{error}</small>}
  </div>;
}
