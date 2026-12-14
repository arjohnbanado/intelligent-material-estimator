import { useEffect, useState } from "react";
import { getLocalAiStatus } from "../api/floorPlans";

const labels = {
  checking: "Checking…",
  ready: "Ready",
  busy: "Busy",
  offline: "Offline",
  slow: "Slow to respond",
  unavailable: "Status unavailable",
  vision_missing: "Drawing review needs setup",
  summary_missing: "Drawing review only",
  disconnected: "Connection lost",
};
type Status = keyof typeof labels;

export function LocalAiStatus({ projectId, processing }: { projectId: string; processing: boolean }) {
  const [status, setStatus] = useState<Status>("checking");
  useEffect(() => {
    let request: AbortController | undefined;
    let timer: number | undefined;
    function stop() {
      request?.abort();
      window.clearTimeout(timer);
    }
    async function check() {
      stop();
      if (document.hidden) return;
      if (!navigator.onLine) {
        setStatus("disconnected");
        return;
      }
      const controller = new AbortController();
      request = controller;
      try {
        const value = await getLocalAiStatus(projectId, AbortSignal.any([controller.signal, AbortSignal.timeout(8000)]));
        if (!controller.signal.aborted)
          setStatus(typeof value === "string" && Object.hasOwn(labels, value) ? value as Status : "unavailable");
      } catch {
        if (!controller.signal.aborted) setStatus("unavailable");
      } finally {
        if (!controller.signal.aborted) timer = window.setTimeout(check, 10000);
      }
    }
    void check();
    document.addEventListener("visibilitychange", check);
    window.addEventListener("online", check);
    window.addEventListener("offline", check);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", check);
      window.removeEventListener("online", check);
      window.removeEventListener("offline", check);
    };
  }, [projectId, processing]);

  return <span className="local-ai-status" data-status={status} role="status">
    Local AI · {labels[status]}
  </span>;
}
