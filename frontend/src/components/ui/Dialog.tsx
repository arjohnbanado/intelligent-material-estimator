import { useEffect, useId, useRef, type ReactNode } from "react";

type Props = {
  title: string;
  description?: string;
  busy?: boolean;
  onClose: () => void;
  children: ReactNode;
};

export function Dialog({ title, description, busy, onClose, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const element = ref.current!;
    element.showModal();
    return () => element.close();
  }, []);

  return <dialog ref={ref} className="project-dialog" aria-labelledby={id}
    aria-describedby={description ? id + "-description" : undefined}
    onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}>
    <h2 id={id}>{title}</h2>
    {description && <p id={id + "-description"} className="dialog-description">{description}</p>}
    {children}
  </dialog>;
}
