import { BomActions } from "./BomActions";
import { Link } from "react-router-dom";
import type { BomEntry } from "../api/boms";
import { bomRoute } from "../bomRoute";
import { DisplayDate } from "./DisplayDate";
import { useEffect, useState } from "react";
import { sessionFetch } from "../api/sessionFetch";
import { ProjectLoading } from "./ProjectLoading";
import { WorkspaceIcon } from "./WorkspaceIcon";
import "./bomHistory.css";

type Props = {
  entries: BomEntry[] | null;
  projectId: string;
  error: string;
  retry: () => void;
  onSaved: (updated: BomEntry) => void;
  onDeleted: (id: string) => void;
};

export function BomHistory({
  entries,
  projectId,
  error,
  retry,
  onSaved,
  onDeleted,
}: Props) {
  return (
    <main className="project-content">
      <title>Bills of Materials — SpecPlan BOM</title>
      <header className="project-heading">
        <div className="heading-copy">
          <h1>Bills of Materials</h1>
          <p>
            Open a drawing’s estimate to review its materials and quantities.
          </p>
        </div>
      </header>
      <section
        className="project-panel history-panel"
        aria-labelledby="history-title"
      >
        <h2 id="history-title">Saved records</h2>
        {error ? (
          <p className="notice" role="alert">
            {error} <button onClick={retry}>Retry</button>
          </p>
        ) : !entries ? (
          <ProjectLoading view="history" />
        ) : entries.length ? (
          <ul className="history-list">
            {entries.map((entry) => (
              <EstimateRow
                key={entry.id}
                entry={entry}
                projectId={projectId}
                onSaved={onSaved}
                onDeleted={onDeleted}
              />
            ))}
          </ul>
        ) : (
          <div className="history-empty">
            <WorkspaceIcon name="history" />
            <h3>No bills of materials yet</h3>
            <p>
              Generate a bill of materials from this project’s floor plan to see
              it here.
            </p>
            <Link to={"/projects/" + encodeURIComponent(projectId)}>
              Generate <WorkspaceIcon name="arrow" />
            </Link>
          </div>
        )}
      </section>
    </main>
  );
}

function EstimateRow({
  entry,
  projectId,
  onSaved,
  onDeleted,
}: { entry: BomEntry } & Pick<Props, "projectId" | "onSaved" | "onDeleted">) {
  const name = entry.display_name ?? entry.filename;
  const to = bomRoute(projectId, entry.id);
  return (
    <li className="history-row">
      <Link className="estimate-link" to={to}>
        <EstimateThumbnail id={entry.id} />
        <span className="estimate-info">
          <strong>{name}</strong>
          <span className="estimate-meta">
            {entry.pages === 1 ? "1 page" : `${entry.pages} pages`}
            <span aria-hidden="true">·</span>
            <DisplayDate value={entry.created_at} />
          </span>
        </span>
      </Link>
      <BomActions entry={entry} onSaved={onSaved} onDeleted={onDeleted} />
    </li>
  );
}

function EstimateThumbnail({ id }: { id: string }) {
  const url = `/api/boms/${id}/pages/1?thumbnail=true`;
  const [retry, setRetry] = useState(false);
  const [fallback, setFallback] = useState<string>();
  useEffect(() => {
    if (!retry) return;
    // Native lazy images cannot renew an expired access cookie.
    const controller = new AbortController();
    let objectUrl: string | undefined;
    sessionFetch(url, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) return;
        const blob = await response.blob();
        if (!controller.signal.aborted) {
          objectUrl = URL.createObjectURL(blob);
          setFallback(objectUrl);
        }
      })
      .catch(() => {
        /* Keep the file icon if the preview cannot be loaded. */
      });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [retry, url]);
  return (
    <span className="estimate-thumbnail" aria-hidden="true">
      {retry && !fallback ? (
        <WorkspaceIcon name="plan" />
      ) : (
        <img
          src={fallback ?? url}
          alt=""
          loading="lazy"
          onError={() => {
            setRetry(true);
            setFallback(undefined);
          }}
        />
      )}
    </span>
  );
}
