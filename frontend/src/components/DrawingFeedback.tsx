export function DrawingScan() {
  return (
    <div className="drawing-scan" role="status">
      <svg aria-hidden="true" width="88" height="76" viewBox="0 0 88 76" fill="none">
        <rect x="13" y="6" width="62" height="64" rx="6" fill="#fffdf6" stroke="#bebfac" />
        <g stroke="#65705f" strokeWidth="2" strokeLinejoin="round">
          <path d="M25 18h38v36H48m-8 0H25V18Zm22 0v17h16M25 39h12v15" />
          <path d="M25 61h11m5 0h12" opacity=".5" />
        </g>
        <g className="drawing-scan-line">
          <rect x="9" y="16" width="70" height="6" rx="3" fill="#bb542d" opacity=".14" />
          <path d="M10 19h68" stroke="#b64c27" strokeWidth="2" strokeLinecap="round" />
        </g>
      </svg>
      <span>Reviewing drawing…</span>
    </div>
  );
}

type FeedbackProps = {
  file: File;
  showPreview: boolean;
  message: string;
  onChoose: () => void;
};

export function DrawingUploadIssue({ file, showPreview, message, onChoose }: FeedbackProps) {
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
        <h3>Let’s try that upload again</h3>
        <p className="drawing-issue-file">{file.name}</p>
        <p className="drawing-issue-reason">{message}</p>
      </div>
      <UploadDrawingButton onChoose={onChoose} />
    </div>
  );
}
import { useEffect, useRef } from "react";

export function DrawingThumbnail({ file }: { file: File }) {
  const image = useRef<HTMLImageElement>(null);
  useEffect(() => {
    const element = image.current!;
    const url = URL.createObjectURL(file);
    element.hidden = false;
    element.src = url;
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return <img className="drawing-thumbnail" ref={image} alt={`Selected image: ${file.name}`}
    onError={event => { event.currentTarget.hidden = true; }} />;
}

export function UploadDrawingButton({ onChoose }: { onChoose: () => void }) {
  return <button type="button" className="submit" onClick={onChoose}>
    Upload floor plan <span aria-hidden="true">↑</span>
  </button>;
}

