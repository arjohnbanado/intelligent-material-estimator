import { useState } from "react";
import { Dialog } from "./Dialog";

type Props = {
  title: string;
  description: string;
  confirmLabel: string;
  pendingLabel: string;
  failureMessage: string;
  destructive?: boolean;
  onConfirm: () => Promise<void>;
  onClose: () => void;
};

export function ConfirmDialog(props: Props) {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  async function confirm() {
    setBusy(true);
    setFailed(false);
    try {
      await props.onConfirm();
      props.onClose();
    } catch {
      setFailed(true);
      setBusy(false);
    }
  }
  return <Dialog title={props.title} description={props.description} busy={busy} onClose={props.onClose}>
    {failed && <p role="alert" className="field-error">{props.failureMessage}</p>}
    <footer>
      <button autoFocus disabled={busy} onClick={props.onClose}>Cancel</button>
      <button className={props.destructive ? "submit danger-submit" : "submit"} disabled={busy} onClick={confirm}>
        {busy ? props.pendingLabel : props.confirmLabel}
      </button>
    </footer>
  </Dialog>;
}
