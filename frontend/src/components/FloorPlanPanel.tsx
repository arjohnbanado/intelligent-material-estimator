import { useEffect, useRef, useState } from "react";
import { planRequest, planUrl, type FloorPlan } from "../api/floorPlans";
import { ConfirmDialog } from "./ui/ConfirmDialog";
import { FloorPlanViewer } from "./FloorPlanViewer";
import { DrawingScan, DrawingUploadIssue } from "./DrawingFeedback";

export function FloorPlanPanel({ projectId }: { projectId: string }) {
  const url = planUrl(projectId);
  const [plan, setPlan] = useState<FloorPlan | null>(null);
  const [state, setState] = useState<"loading" | "unavailable" | "ready" | "checking">("loading");
  const [message, setMessage] = useState("");
  const [filename, setFilename] = useState("");
  const [removing, setRemoving] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const picker = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const controller = new AbortController();
    setState("loading");
    planRequest(url, { signal: controller.signal }).then(value => {
      if (!controller.signal.aborted) { setPlan(value); setState("ready"); setMessage(""); }
    }).catch(() => { if (!controller.signal.aborted) setState("unavailable"); });
    return () => controller.abort();
  }, [url, attempt]);

  async function upload(file: File) {
    setFilename(file.name);
    if (!/\.(pdf|png|jpe?g|webp)$/i.test(file.name)) { setMessage("Unsupported file. Choose a PDF, PNG, JPG or WebP drawing."); return; }
    if (!file.size || file.size > 20 * 1024 * 1024) { setMessage("Choose a non-empty file no larger than 20 MiB."); return; }
    if (file.name.length > 255) { setMessage("Shorten the filename to 255 characters or fewer."); return; }
    setState("checking"); setMessage("");
    try {
      setPlan(await planRequest(url + "?filename=" + encodeURIComponent(file.name), {
        method: "POST", headers: { "X-Requested-With": "SpecPlan", "Content-Type": "application/octet-stream" }, body: file,
      }));
    } catch (error) {
      setMessage(error instanceof TypeError ? "Connection interrupted. Refresh to check whether the drawing was saved." :
        error instanceof Error ? error.message : "Upload failed. Try again.");
    } finally { setState("ready"); }
  }
  return <section className="project-panel plan-panel">
    <header><h2>Floor plan</h2>{plan && <button aria-label="Remove floor plan" title="Remove floor plan" onClick={() => setRemoving(true)}>×</button>}</header>
    {plan ? <>
      <p className="drawing-name">{plan.filename}</p>
      <FloorPlanViewer key={plan.id} projectId={projectId} plan={plan} />
      <button className="submit" disabled title="BOM generation is coming later">Generate BOM</button>
    </> : <div className="drawing-prompt drawing-empty">
      {state === "unavailable" ? <><p>Couldn’t load the project drawing.</p><button onClick={() => setAttempt(attempt + 1)}>Retry</button></> :
       state === "checking" ? <DrawingScan /> :
       state === "loading" ? <p role="status">Loading floor plan…</p> :
       message ? <DrawingUploadIssue filename={filename} message={message} onChoose={() => picker.current?.click()} /> :
       <><p>Choose a drawing with a floor plan and symbol legend.</p><small>PDF (up to 12 pages), PNG, JPG or WebP · 20 MiB maximum</small>
       <button className="submit" onClick={() => picker.current?.click()}>Upload floor plan ↑</button></>}
    </div>}
    <input hidden ref={picker} type="file" accept=".pdf,.png,.jpg,.jpeg,.webp" onChange={e => {
      const file = e.target.files?.[0]; e.target.value = ""; if (file) void upload(file);
    }} />
    {removing && plan && <ConfirmDialog destructive title="Remove floor plan?" description={`Remove “${plan.filename}” from this project to choose another drawing.`}
      confirmLabel="Remove drawing" pendingLabel="Removing…" failureMessage="Couldn’t remove the drawing. Refresh and try again."
      onClose={() => setRemoving(false)} onConfirm={async () => {
        await planRequest(url + "/" + plan.id, { method: "DELETE", headers: { "X-Requested-With": "SpecPlan" } });
        setPlan(null); setMessage("");
      }} />}
  </section>;
}
