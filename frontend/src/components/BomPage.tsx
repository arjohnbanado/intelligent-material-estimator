import { useEffect, useState } from "react";
import { getBom, listBoms, type BomDetail, type BomEntry, type MaterialRow } from "../api/boms";
import { Header } from "./Header";
import { FloorPlanViewer } from "./FloorPlanViewer";
import { ProjectLoading } from "./ProjectLoading";

const columns: { key: keyof MaterialRow; label: string }[] = [
  { key: "category", label: "Category" }, { key: "item", label: "Item" },
  { key: "quantity", label: "Quantity" }, { key: "unit", label: "Unit" },
];

export function BomPage({ id }: { id?: string }) {
  const [bom, setBom] = useState<BomDetail | null>(null);
  const [history, setHistory] = useState<BomEntry[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        if (id) setBom(await getBom(id, controller.signal));
        else setHistory(await listBoms(controller.signal));
      } catch (err) {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : "Couldn’t load BOM records.");
      }
    }
    void load();
    return () => controller.abort();
  }, [id]);
  const title = id ? "Bill of materials" : "BOM history";
  return <div className="app-shell">
    <title>{title + " — SpecPlan BOM"}</title>
    <Header><nav className="account-tools"><a className="exit-button" href="/projects">Projects</a>
      {id && <a className="exit-button" href="/boms">BOM history</a>}</nav></Header>
    <main className="project-index">
      <section className="project-hero"><div><h1>{title}</h1>
        <p>{bom ? bom.project_name + " · " + bom.filename : id ? "Equipment quantities and their source drawing." : "Review past estimates and the drawings used to generate them."}</p>
      </div></section>
      {error ? <p role="alert" className="notice">{error} <button onClick={() => window.location.reload()}>Retry</button></p> :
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
          <a className="project-card" href={"/boms/" + entry.id}><h2>{entry.project_name}</h2><p>{entry.filename}</p>
            <footer><time dateTime={entry.created_at}>{new Date(entry.created_at).toLocaleString()}</time><span>View BOM ↗</span></footer></a>
        </li>)}</ul> : <section className="empty-projects"><h2>No bills of materials yet</h2><p>Generate a BOM from a project drawing to see it here.</p></section> :
          <ProjectLoading detail={Boolean(id)} />}
    </main>
  </div>;
}
