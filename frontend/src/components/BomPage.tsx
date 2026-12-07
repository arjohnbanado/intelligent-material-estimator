import { DisplayDate } from "./DisplayDate";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { useEffect, useState } from "react";
import { getBom, listBoms, type BomDetail, type BomEntry, type MaterialRow } from "../api/boms";
import { FloorPlanViewer } from "./FloorPlanViewer";
import { ProjectLoading } from "./ProjectLoading";

import { bomRoute } from "../bomRoute";

const columns: { key: keyof MaterialRow; label: string }[] = [
  { key: "category", label: "Category" }, { key: "item", label: "Item" },
  { key: "quantity", label: "Quantity" }, { key: "unit", label: "Unit" },
];

export function BomPage({ id, sessionReady }: { id?: string; sessionReady: boolean }) {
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
        else if (projectId) setHistory(await listBoms(controller.signal, projectId));
      } catch (err) {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : "Couldn’t load BOM records.");
      }
    }
    void load();
    return () => controller.abort();
  }, [id, projectId, sessionReady]);
  if (!id && !projectId) return <Navigate to="/projects" replace />;
  const title = id ? "Bill of materials" : "BOM history";
  return <>
    <title>{title + " — SpecPlan BOM"}</title>
    <main className="project-index">
      <section className="project-hero"><div><h1>{title}</h1>
        <p>{bom ? bom.project_name + " · " + bom.filename : id ? "Equipment quantities and their source drawing." : "Review estimates generated from this project’s drawings."}</p>
      </div></section>
      {error ? <p role="alert" className="notice">{error} <button onClick={() => navigate({ search: params.toString() }, { replace: true })}>Retry</button></p> :
        bom ? <>
          <div className="bom-results">
            <section className="project-panel"><h2>Materials</h2>
              {bom.rows.length ? <div className="bom-table-scroll"><table><thead><tr>{columns.map(c => <th key={c.key} scope="col">{c.label}</th>)}</tr></thead>
                <tbody>{bom.rows.map((row, i) => <tr key={i}>{columns.map(c => <td key={c.key}>{row[c.key]}</td>)}</tr>)}</tbody></table></div> :
                <p>No BOM items could be identified. Use a drawing that shows the equipment group (category), the material or device (item), how much is needed (quantity), and how it is measured (unit), such as 5 dome cameras in pieces.</p>}
            </section>
            <aside className="project-panel"><h2>AI summary</h2><p>{bom.summary}</p></aside>
          </div>
          <section className="project-panel"><h2>Reference drawing</h2><p>{bom.filename}</p>
            <FloorPlanViewer plan={bom} source={"/api/boms/" + bom.id} /></section>
        </> : history ? history.length ? <ul className="project-grid">{history.map(entry => <li key={entry.id}>
          <Link className="project-card" to={bomRoute(projectId, entry.id)}><h2>{entry.project_name}</h2><p>{entry.filename}</p>
            <footer><DisplayDate label="Generated" value={entry.created_at} /><span>View BOM ↗</span></footer></Link>
        </li>)}</ul> : <section className="empty-projects"><h2>No bills of materials yet</h2><p>Generate a BOM from a project drawing to see it here.</p></section> :
          <ProjectLoading view={id ? "bom" : "history"} />}
    </main>
  </>;
}
