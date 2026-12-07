import { useSyncExternalStore } from "react";
import { planUrl } from "./floorPlans";
import { sessionFetch } from "./sessionFetch";

type Upload = { id: string; project: string; account: string; file: File };
type Failure = { error?: string; retryable?: boolean };
function drawingFailure(error: string, retryable?: boolean): Failure {
  if (/local vision check|check ollama|qwen2\.5vl/i.test(error)) {
    return { error: "We couldn’t finish checking your drawing. Try again in a moment.", retryable: true };
  }
  return { error, retryable: retryable ?? /another drawing is being checked/i.test(error) };
}

type StoredUpload = Upload & Failure;
type Progress = { upload: Upload } & Failure;
const progress = new Map<string, Progress>();
const running = new Set<string>();
const listeners = new Set<() => void>();
const account = () => localStorage.getItem("specplan.account-change") ?? "";
const projectKey = (upload: Upload) => upload.account + ":" + upload.project;

function publish(upload: Upload, next?: Progress) {
  const key = projectKey(upload);
  if (next) progress.set(key, next);
  else if (progress.get(key)?.upload.id === upload.id) progress.delete(key);
  listeners.forEach(notify => notify());
}

function subscribe(notify: () => void) {
  listeners.add(notify);
  return () => { listeners.delete(notify); };
}

export function useFloorPlanUpload(project: string) {
  return useSyncExternalStore(subscribe, () => progress.get(account() + ":" + project));
}

let database: Promise<IDBDatabase> | undefined;
function openQueue() {
  if (!database) database = new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open("specplan-floor-plan-uploads", 1);
    request.onupgradeneeded = () => {
      request.result.createObjectStore("uploads", { keyPath: ["account", "project"] });
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => { database = undefined; reject(request.error); };
  });
  return database;
}

async function transaction<T>(mode: IDBTransactionMode, action: (store: IDBObjectStore) => IDBRequest<T>) {
  const db = await openQueue();
  return new Promise<T>((resolve, reject) => {
    const tx = db.transaction("uploads", mode);
    const request = action(tx.objectStore("uploads"));
    tx.oncomplete = () => resolve(request.result);
    tx.onabort = () => reject(tx.error ?? new Error("Upload storage unavailable."));
  });
}

// Another tab may already have replaced this attempt. Never erase its file.
async function finishUpload(upload: Upload, failure?: Failure) {
  const key = [upload.account, upload.project];
  await transaction("readwrite", store => {
    const request = store.get(key);
    request.onsuccess = () => {
      if (request.result?.id !== upload.id) return;
      if (failure) store.put({ ...upload, ...failure });
      else store.delete(key);
    };
    return request;
  });
}

async function deliver(upload: Upload, foreground = false) {
  if (running.has(upload.id)) return;
  running.add(upload.id);
  publish(upload, { upload });
  try {
    let delay = 1000;
    while (upload.account === account()) {
      let response: Response;
      try {
        response = await sessionFetch(planUrl(upload.project) + "/uploads/" + upload.id
          + "?filename=" + encodeURIComponent(upload.file.name), {
          method: "PUT", body: upload.file,
          headers: { "X-Requested-With": "SpecPlan", "Content-Type": "application/octet-stream" },
        }, foreground);
        if (response.status === 502 || response.status === 504) throw new Error("Upload connection interrupted.");
      } catch {
        foreground = false;
        // A lost response can mean the server already accepted this attempt.
        await new Promise(resolve => setTimeout(resolve, delay));
        delay = Math.min(delay * 2, 15000);
        continue;
      }
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        const error = typeof body?.detail === "string" ? body.detail : "Upload failed. Please try again.";
        const failure = drawingFailure(error, response.status === 429 || response.status === 503);
        await finishUpload(upload, failure);
        publish(upload, { upload, ...failure });
        return;
      }
      break;
    }
    await finishUpload(upload);
    publish(upload);
  } catch (error) {
    publish(upload, { upload, error: error instanceof Error ? error.message : "Upload failed. Please try again." });
  } finally {
    running.delete(upload.id);
  }
}

export async function queueUpload(project: string, file: File) {
  const id = crypto.randomUUID();
  const upload = { id, project, file, account: account() };
  await transaction("readwrite", store => store.put(upload));
  void deliver(upload, true);
}

export async function resumeUploads() {
  const uploads: StoredUpload[] = await transaction("readonly", store => store.getAll());
  for (const upload of uploads) {
    if (upload.account !== account()) await finishUpload(upload);
    else if (upload.error) {
      publish(upload, { upload, ...drawingFailure(upload.error, upload.retryable) });
    }
    else void deliver(upload);
  }
}
