import { useEffect, useState } from "react";
import { getSession, signOut } from "../api/auth";

export function Workspace() {
  const [name, setName] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    async function checkSession() {
      try {
        const user = await getSession(controller.signal);
        if (!user) window.location.replace("/login");
        else {
          setName(user.name);
          setError("");
        }
      } catch {
        if (!controller.signal.aborted) {
          setName("");
          setError("Couldn’t check your session. Refresh to try again.");
        }
      }
    }
    void checkSession();
    window.addEventListener("focus", checkSession);
    return () => {
      controller.abort();
      window.removeEventListener("focus", checkSession);
    };
  }, []);

  async function logout() {
    try {
      await signOut();
      window.location.replace("/login");
    } catch {
      setError("Couldn’t sign out. Please try again.");
    }
  }

  return (
    <main className="signup py-12">
      <h1>Your <em>workspace.</em></h1>
      {name && <>
        <p className="intro">Welcome, {name}.</p>
        <button className="submit" onClick={logout}>Sign out</button>
      </>}
      <p role="status" className="notice">{error || (!name && "Checking your session…")}</p>
    </main>
  );
}
