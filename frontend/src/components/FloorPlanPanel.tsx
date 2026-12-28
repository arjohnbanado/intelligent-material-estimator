import { queueUpload, useFloorPlanUpload } from "../api/floorPlanUploads";
import { useNavigate } from "react-router-dom";
import { useEffect, useRef, useState } from "react";
import { planRequest, planUrl, type FloorPlan } from "../api/floorPlans";
import { ConfirmDialog } from "./ui/ConfirmDialog";
import { FloorPlanViewer } from "./FloorPlanViewer";
import {
  DrawingScan,
  DrawingUploadIssue,
  UploadDrawingButton,
} from "./DrawingFeedback";
import { bomRoute } from "../bomRoute";
import { generateBom } from "../api/boms";
import { LocalAiStatus } from "./LocalAiStatus";

export function FloorPlanPanel({ projectId }: { projectId: string }) {
  const navigate = useNavigate();
  const url = planUrl(projectId);
  const [plan, setPlan] = useState<FloorPlan | null>(null);
  const [state, setState] = useState<
    "loading" | "unavailable" | "ready" | "saving"
  >("loading");
  const [message, setMessage] = useState("");
  const transfer = useFloorPlanUpload(projectId);
  const [selection, setSelected] = useState<File | null>(null);
  const selected = selection ?? transfer?.upload.file;
  const issue = message || transfer?.error;
  const checking = !message && transfer && !transfer.error;
  // Vector files use the server-rendered preview after validation.
  const showPreview =
    !!selected &&
    selected.size > 0 &&
    selected.size <= 20 * 1024 * 1024 &&
    /\.(png|jpe?g|webp)$/i.test(selected.name);
  const [removing, setRemoving] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [generating, setGenerating] = useState(false);
  const [generationError, setGenerationError] = useState("");
  const picker = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (transfer && !transfer.error) return;
    const controller = new AbortController();
    setState("loading");
    planRequest(url, { signal: controller.signal })
      .then((value) => {
        if (!controller.signal.aborted) {
          setPlan(value);
          setState("ready");
          setMessage("");
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setState("unavailable");
      });
    return () => controller.abort();
  }, [url, attempt, transfer]);

  async function upload(file: File) {
    setSelected(file);
    if (!/\.(pdf|svg|png|jpe?g|webp)$/i.test(file.name)) {
      setMessage("Unsupported file. Choose a PDF, SVG, PNG, JPG or WebP drawing.");
      return;
    }
    if (!file.size || file.size > 20 * 1024 * 1024) {
      setMessage("Choose a non-empty file no larger than 20 MiB.");
      return;
    }
    if (file.name.length > 255) {
      setMessage("Shorten the filename to 255 characters or fewer.");
      return;
    }
    setState("saving");
    setMessage("");
    try {
      await queueUpload(projectId, file);
      setSelected(null);
    } catch {
      setMessage("Couldn’t save the upload in this browser. Check available storage and try again.");
    } finally {
      setState("ready");
    }
  }
  async function generate() {
    if (!plan || generating) return;
    setGenerating(true);
    setGenerationError("");
    try {
      const bom = await generateBom(url, plan.id);
      setPlan(null);
      navigate(bomRoute(projectId, bom.id));
    } catch (error) {
      setGenerationError(
        error instanceof Error && !(error instanceof TypeError)
          ? error.message
          : "Connection interrupted. Retry generation or check BOM history.",
      );
    } finally {
      setGenerating(false);
    }
  }
  return (
    <section className="project-panel plan-panel">
      <header>
        <div className="floor-plan-title">
          <h2>Floor plan</h2>
          <LocalAiStatus projectId={projectId} processing={Boolean(checking || generating)} />
        </div>
        {plan && (
          <button
            disabled={generating}
            aria-label="Remove floor plan"
            title="Remove floor plan"
            onClick={() => setRemoving(true)}
          >
            ×
          </button>
        )}
      </header>
      {plan ? (
        <>
          <FloorPlanViewer
            key={plan.id}
            source={url + "/" + plan.id}
            plan={plan}
          />
          <div className="bom-generate">
            <button className="submit" disabled={generating} onClick={generate}>
              {generating && (
                <span className="bom-spinner" aria-hidden="true" />
              )}
              {generating ? "Generating BOM…" : "Generate BOM"}
            </button>
            <p className="field-error" role="alert">
              {generationError}
            </p>
          </div>
        </>
      ) : (
        <div className="drawing-prompt drawing-empty">
          {state === "unavailable" ? (
            <>
              <p>Couldn’t load the project drawing.</p>
              <button onClick={() => setAttempt(attempt + 1)}>Retry</button>
            </>
          ) : checking ? (
            <DrawingScan preview={selected && showPreview ? selected : undefined} />
          ) : state === "saving" ? (
            <p role="status">Preparing upload…</p>
          ) : state === "loading" ? (
            <p role="status">Loading floor plan…</p>
          ) : issue && selected ? (
            <DrawingUploadIssue
              file={selected}
              showPreview={showPreview}
              message={issue}
              onRetry={!message && transfer?.retryable ? () => void upload(selected) : undefined}
              onChoose={() => picker.current?.click()}
            />
          ) : (
            <>
              <p className="upload-instruction">
                Select a drawing with a symbol key
              </p>
              <small className="upload-formats">
                PDF (up to 12 pages), SVG, PNG, JPG or WebP · Up to 20 MiB
              </small>
              <UploadDrawingButton onChoose={() => picker.current?.click()} />
            </>
          )}
        </div>
      )}
      <input
        hidden
        ref={picker}
        type="file"
        accept=".pdf,.svg,.png,.jpg,.jpeg,.webp"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) void upload(file);
        }}
      />
      {removing && plan && (
        <ConfirmDialog
          destructive
          title="Remove floor plan?"
          description={`Remove “${plan.filename}” from this project to choose another drawing.`}
          confirmLabel="Remove drawing"
          pendingLabel="Removing…"
          failureMessage="Couldn’t remove the drawing. Refresh and try again."
          onClose={() => setRemoving(false)}
          onConfirm={async () => {
            await planRequest(url + "/" + plan.id, {
              method: "DELETE",
              headers: { "X-Requested-With": "SpecPlan" },
            });
            setPlan(null);
            setMessage("");
            setGenerationError("");
          }}
        />
      )}
    </section>
  );
}
