import { useEffect, useRef } from "react";
import { DrawingFileInfo } from "./DrawingFileInfo";

export function DrawingScan({ preview }: { preview?: File }) {
  return (
    <>
      {preview ? <DrawingThumbnail file={preview} scanning /> : (
      <svg aria-hidden="true" width="88" height="76" viewBox="0 0 88 76" fill="none">
        <rect x="13" y="6" width="62" height="64" rx="6" fill="#fffdf6" stroke="#bebfac" />
        <g stroke="#65705f" strokeWidth="2" strokeLinejoin="round">
          <path d="M25 18h38v36H48m-8 0H25V18Zm22 0v17h16M25 39h12v15" />
          <path d="M25 61h11m5 0h12" opacity=".5" />
        </g>
        <g className="scan-icon-line">
          <rect x="9" y="16" width="70" height="6" rx="3" fill="#bb542d" opacity=".14" />
          <path d="M10 19h68" stroke="#b64c27" strokeWidth="2" strokeLinecap="round" />
        </g>
      </svg>
      )}
      <span className="drawing-scan" role="status">Reviewing drawing…</span>
    </>
  );
}

type FeedbackProps = {
  file: File;
  showPreview: boolean;
  message: string;
  onRetry?: () => void;
  onChoose: () => void;
};

export function DrawingUploadIssue({ file, showPreview, message, onRetry, onChoose }: FeedbackProps) {
  return (
    <div className="drawing-issue">
      {showPreview && <DrawingThumbnail file={file} />}
      <div role="alert">
        <span className="drawing-issue-icon" aria-hidden="true">
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none">
            <path d="M10.3 4.5a2 2 0 0 1 3.4 0l8 14A2 2 0 0 1 20 21H4a2 2 0 0 1-1.7-2.5z" fill="#b65d16" />
            <path d="M12 8.5v5" stroke="white" strokeWidth="2" strokeLinecap="round" />
            <circle cx="12" cy="17" r="1.2" fill="white" />
          </svg>
        </span>
        <h3>{onRetry ? "Your upload was interrupted" : "This drawing couldn’t be uploaded"}</h3>
        {!showPreview && <p className="drawing-issue-file">{file.name}</p>}
        <p className="drawing-issue-reason">{message}</p>
      </div>
      <div className="drawing-issue-actions">
        {onRetry && <button type="button" className="submit" onClick={onRetry}>Retry</button>}
        <UploadDrawingButton onChoose={onChoose} secondary={!!onRetry} />
      </div>
    </div>
  );
}

function DrawingThumbnail({ file, scanning = false }: { file: File; scanning?: boolean }) {
  const image = useRef<HTMLImageElement>(null);
  useEffect(() => {
    const element = image.current!;
    const url = URL.createObjectURL(file);
    element.hidden = false;
    element.src = url;
    return () => URL.revokeObjectURL(url);
  }, [file]);
  const size = file.size < 1024 * 1024
    ? `${Math.max(1, Math.round(file.size / 1024))} KiB`
    : `${(file.size / (1024 * 1024)).toFixed(1)} MiB`;
  return <figure className="drawing-attachment">
    <div className="attachment-preview">
      <span className={scanning ? "thumbnail-sheet is-scanning" : "thumbnail-sheet"}>
        <img ref={image} alt={`Selected image: ${file.name}`}
          onError={event => { event.currentTarget.hidden = true; }} />
      </span>
    </div>
    <figcaption><DrawingFileInfo filename={file.name} detail={size} /></figcaption>
  </figure>;
}

export function UploadDrawingButton({ onChoose, secondary = false }: { onChoose: () => void; secondary?: boolean }) {
  return <button type="button" className={secondary ? undefined : "submit"} onClick={onChoose}>
    Upload floor plan <span aria-hidden="true">↑</span>
  </button>;
}

