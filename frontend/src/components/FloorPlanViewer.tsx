import { useLayoutEffect, useRef, useState } from "react";
import { planUrl, type FloorPlan } from "../api/floorPlans";

export function FloorPlanViewer({ projectId, plan }: { projectId: string; plan: FloorPlan }) {
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(1);
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const scroll = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; left: number; top: number } | null>(null);
  const center = useRef({ x: .5, y: .5 });
  function changeZoom(value: number) {
    const el = scroll.current;
    if (el) center.current = { x: (el.scrollLeft + el.clientWidth / 2) / el.scrollWidth,
      y: (el.scrollTop + el.clientHeight / 2) / el.scrollHeight };
    setZoom(value);
  }
  useLayoutEffect(() => {
    const el = scroll.current;
    if (el) el.scrollTo(center.current.x * el.scrollWidth - el.clientWidth / 2, center.current.y * el.scrollHeight - el.clientHeight / 2);
  }, [zoom, page]);
  return <>
    <div className="drawing-controls">
      {plan.pages > 1 && <label>Page <select value={page} onChange={e => {
        setPage(Number(e.target.value)); setFailed(false); changeZoom(1);
      }}>{Array.from({length: plan.pages}, (_, i) => <option key={i} value={i + 1}>{i + 1} / {plan.pages}</option>)}</select></label>}
      <button aria-label="Zoom out" disabled={zoom <= 1} onClick={() => changeZoom(zoom - .5)}>−</button>
      <output>{zoom * 100}%</output>
      <button aria-label="Zoom in" disabled={zoom >= 5} onClick={() => changeZoom(zoom + .5)}>+</button>
      <button onClick={() => changeZoom(1)}>Fit</button>
    </div>
    <div className="drawing-viewport" ref={scroll} tabIndex={0} role="region" aria-label="Drawing. Zoom in, then drag, swipe or use arrow keys to pan."
      style={{ cursor: zoom > 1 ? "grab" : "default" }}
      onPointerDown={e => {
        if (zoom === 1 || e.pointerType === "touch" || e.button !== 0 || failed) return;
        const el = e.currentTarget;
        el.setPointerCapture(e.pointerId);
        drag.current = { x: e.clientX, y: e.clientY, left: el.scrollLeft, top: el.scrollTop };
      }}
      onPointerMove={e => { if (drag.current) e.currentTarget.scrollTo(drag.current.left + drag.current.x - e.clientX, drag.current.top + drag.current.y - e.clientY); }}
      onLostPointerCapture={() => { drag.current = null; }}>
      {failed ? <div className="drawing-prompt">Preview unavailable. <button onClick={() => { setRetry(retry + 1); setFailed(false); }}>Retry preview</button></div> :
        <img alt={`${plan.filename}, page ${page}`} draggable={false} onError={() => setFailed(true)}
          src={`${planUrl(projectId)}/${plan.id}/pages/${page}?v=${retry}`}
          style={{ width: zoom * 100 + "%", height: zoom * 100 + "%" }} />}
    </div>
    <small>Zoom in to pan. Drag or swipe to move around the drawing.</small>
  </>;
}
