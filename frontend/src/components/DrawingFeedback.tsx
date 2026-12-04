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
  filename: string;
  message: string;
  onChoose: () => void;
};

export function DrawingUploadIssue({ filename, message, onChoose }: FeedbackProps) {
  return (
    <div className="drawing-issue">
      <div role="alert">
        <span className="drawing-issue-icon" aria-hidden="true">!</span>
        <h3>Upload needs attention</h3>
        <p className="drawing-issue-file">{filename}</p>
        <p className="drawing-issue-reason">{message}</p>
      </div>
      <button type="button" className="submit" onClick={onChoose}>
        Choose a drawing <span aria-hidden="true">↑</span>
      </button>
    </div>
  );
}
