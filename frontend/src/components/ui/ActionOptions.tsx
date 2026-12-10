import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";

type Props = {
  label: string;
  trigger: RefObject<HTMLButtonElement | null>;
  icon?: string;
  buttonText?: string;
  disabled?: boolean;
  children: (close: () => void) => ReactNode;
};

export function ActionOptions({ label, trigger, icon = "•••", buttonText, disabled, children }: Props) {
  const [open, setOpen] = useState(false);
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function dismiss(event: PointerEvent) {
      if (!container.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [open]);

  return <div className="project-actions" ref={container}
    onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false); }}
    onKeyDown={event => { if (open && event.key === "Escape") { setOpen(false); trigger.current?.focus(); } }}>
    <button type="button" ref={trigger} disabled={disabled} className={buttonText ? "submit" : "action-trigger"} aria-label={label}
      aria-expanded={open} onClick={() => setOpen(!open)}>
      {buttonText} <span aria-hidden="true">{icon}</span>
    </button>
    {open && <div className="project-options">{children(() => setOpen(false))}</div>}
  </div>;
}
