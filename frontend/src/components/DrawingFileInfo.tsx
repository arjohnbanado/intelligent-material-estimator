export function DrawingFileInfo({ filename, detail }: { filename: string; detail: string }) {
  const extension = filename.split(".").pop()?.toUpperCase();
  return <div className="drawing-file-info">
    <span className="file-type" aria-hidden="true">{extension}</span>
    <div><strong>{filename}</strong><small>{detail}</small></div>
  </div>;
}
