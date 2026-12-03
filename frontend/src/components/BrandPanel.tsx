function CameraMarker({ x, y }: { x: number; y: number }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <circle r="14" fill="#a74122" stroke="#fffaf0" strokeWidth="2" />
      <g transform="rotate(16)" fill="#fffaf0">
        <rect x="-8" y="-5" width="13" height="8" rx="2" />
        <path d="M5 -3 9 -5V2L5 0ZM-3 3v3h-5v2h7V3Z" />
      </g>
    </g>
  );
}

export function BrandPanel() {
  return (
    <aside className="project-preview" aria-labelledby="preview-heading">
      <h2 id="preview-heading">
        From floor plan to
        <br />
        <em>bill of materials.</em>
      </h2>
      <p>
        Place cameras on the drawing and trace their cable runs to build an
        equipment list for the site.
      </p>
      <figure className="plan-illustration" aria-label="Example estimate">
        <div className="plan-step">
          <p>Floor plan</p>
          <svg viewBox="0 0 180 120" role="img" aria-label="Two cameras marked on a floor plan">
            <path fill="#e8e5d8" d="M12 12h156v96H12z" />
            <g stroke="#545b51" strokeWidth="3" fill="none">
              <path d="M72 108H12V12h156v96H94M111 12v43m0 21v32" />
              <path d="M111 55h57" />
            </g>
            <g fill="none" stroke="#999e8f" strokeWidth="1.5">
              <path d="M72 108V86a22 22 0 0 1 22 22" />
              <rect x="24" y="45" width="17" height="38" rx="3" />
              <path d="M29 45v38m0-19h12" />
              <rect x="54" y="53" width="20" height="23" rx="6" />
            </g>
            <CameraMarker x={35} y={26} />
            <CameraMarker x={149} y={88} />
          </svg>
        </div>
        <span className="estimate-arrow" aria-hidden="true">→</span>
        <div className="estimate-slip">
          <p>Equipment list</p>
          <dl><dt>CCTV cameras</dt><dd>× 2</dd></dl>
        </div>
      </figure>
    </aside>
  );
}
