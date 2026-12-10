import { WorkspaceIcon } from "./WorkspaceIcon";
import { bomRoute } from "../bomRoute";
import { BomActions } from "./BomActions";
import { BomExport } from "./BomExport";
import { BomHistory } from "./BomHistory";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { useEffect, useState } from "react";
import {
  getBom,
  listBoms,
  type BomDetail,
  type BomEntry,
  type MaterialRow,
} from "../api/boms";
import { FloorPlanViewer } from "./FloorPlanViewer";
import { ProjectLoading } from "./ProjectLoading";

const columns: { key: keyof MaterialRow; label: string }[] = [
  { key: "category", label: "Category" },
  { key: "item", label: "Item" },
  { key: "quantity", label: "Quantity" },
  { key: "unit", label: "Unit" },
];

function groupMaterials(rows: MaterialRow[]) {
  const groups = new Map<string, MaterialRow[]>();
  for (const row of rows) {
    const key = row.category.trim().replace(/\s+/g, " ").toLowerCase();
    const group = groups.get(key);
    if (group) group.push(row);
    else groups.set(key, [row]);
  }
  return groups;
}

export function BomPage({
  id,
  sessionReady,
}: {
  id?: string;
  sessionReady: boolean;
}) {
  const [params] = useSearchParams();
  const projectId = params.get("project");
  const navigate = useNavigate();
  const [bom, setBom] = useState<BomDetail | null>(null);
  const [history, setHistory] = useState<BomEntry[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!sessionReady) return;
    const controller = new AbortController();
    async function load() {
      try {
        if (id) setBom(await getBom(id, controller.signal));
        else if (projectId)
          setHistory(await listBoms(controller.signal, projectId));
      } catch (err) {
        if (!controller.signal.aborted)
          setError(
            err instanceof Error ? err.message : "Couldn’t load BOM records.",
          );
      }
    }
    void load();
    return () => controller.abort();
  }, [id, projectId, sessionReady]);
  if (!id) {
    return projectId ? (
      <BomHistory
        entries={history}
        projectId={projectId}
        error={error}
        onSaved={(updated) =>
          setHistory(
            (items) =>
              items?.map((item) => (item.id === updated.id ? updated : item)) ??
              null,
          )
        }
        onDeleted={(deleted) =>
          setHistory(
            (items) => items?.filter((item) => item.id !== deleted) ?? null,
          )
        }
        retry={() => navigate({ search: params.toString() }, { replace: true })}
      />
    ) : (
      <Navigate to="/projects" replace />
    );
  }
  const historyPath = projectId ? bomRoute(projectId) : "/projects";
  const title = "Bill of Materials";
  return (
    <>
      <title>{title + " — SpecPlan BOM"}</title>
      <main className="project-index">
        <div className="bom-detail-tools">
          <Link className="estimate-back" to={historyPath}>
            <WorkspaceIcon name="back" />
            {projectId ? "Back to BOMs" : "Back to projects"}
          </Link>
          {bom && (
            <div className="bom-detail-actions">
            <BomExport key={bom.id} entry={bom} />
            <BomActions
              entry={bom}
              onSaved={(updated) =>
                setBom((current) => current && { ...current, ...updated })
              }
              onDeleted={() => navigate(historyPath, { replace: true })}
            />
            </div>
          )}
        </div>
        <section className="project-hero">
          <div>
            <h1>{title}</h1>
            <p>
              Review the materials and quantities identified in the drawing,
              then compare them with the floor plan below.
            </p>
          </div>
        </section>
        {error ? (
          <p role="alert" className="notice">
            {error}{" "}
            <button
              onClick={() =>
                navigate({ search: params.toString() }, { replace: true })
              }
            >
              Retry
            </button>
          </p>
        ) : bom ? (
          <>
            <div className="bom-results">
              <section className="project-panel">
                <h2>Materials</h2>
                {bom.rows.length ? (
                  <div className="bom-table-scroll">
                    <table>
                      <thead>
                        <tr>
                          {columns.map((c) => (
                            <th key={c.key} scope="col">
                              {c.label}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      {Array.from(groupMaterials(bom.rows).entries()).map(([category, rows]) => <tbody key={category}>
                        {rows.map((row, i) => (
                          <tr key={i}>
                            {columns.map(c => c.key === "category"
                              ? i === 0 && <th key={c.key} scope="rowgroup" rowSpan={rows.length}>{row.category}</th>
                              : <td key={c.key}>{row[c.key]}</td>)}
                          </tr>
                        ))}
                      </tbody>)}
                    </table>
                  </div>
                ) : (
                  <p>
                    No materials could be identified. Use a drawing that shows
                    the equipment group (category), the material or device
                    (item), how much is needed (quantity), and how it is
                    measured (unit), such as 5 dome cameras in pieces.
                  </p>
                )}
              </section>
              <aside className="project-panel">
                <h2>AI summary</h2>
                <p>{bom.summary}</p>
              </aside>
            </div>
            <section className="project-panel">
              <h2>Reference drawing</h2>
              <FloorPlanViewer plan={bom} source={"/api/boms/" + bom.id} />
            </section>
          </>
        ) : (
          <ProjectLoading view="bom" />
        )}
      </main>
    </>
  );
}
