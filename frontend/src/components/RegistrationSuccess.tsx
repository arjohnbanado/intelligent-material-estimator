import { Link, useNavigate } from "react-router-dom";
import { useEffect, useRef, useState } from "react";

const redirectDelay = 5000;

export function RegistrationSuccess() {
  const navigate = useNavigate();
  const heading = useRef<HTMLHeadingElement>(null);
  const [remaining, setRemaining] = useState(redirectDelay);

  useEffect(() => {
    heading.current?.focus();
    const deadline = Date.now() + redirectDelay;
    const tick = window.setInterval(() => {
      setRemaining(Math.max(0, deadline - Date.now()));
    }, 100);
    const redirect = window.setTimeout(
      () => navigate("/login", { replace: true }),
      redirectDelay,
    );
    return () => {
      window.clearInterval(tick);
      window.clearTimeout(redirect);
    };
  }, [navigate]);

  return (
    <section
      className="signup registration-success"
      aria-labelledby="success-title"
    >
      <span className="success-mark" aria-hidden="true">
        ✓
      </span>
      <h1
        id="success-title"
        ref={heading}
        tabIndex={-1}
        aria-describedby="redirect-info"
      >
        Account <em>created.</em>
      </h1>
      <p className="intro" id="redirect-info">
        Your estimator profile is ready. We’ll take you to sign in in five
        seconds.
      </p>
      <div className="redirect-caption" aria-hidden="true">
        <span>Opening sign-in page</span>
        <span>{Math.ceil(remaining / 1000)}s</span>
      </div>
      <progress
        className="redirect-progress"
        aria-label="Time until sign-in"
        max={redirectDelay}
        value={remaining}
        aria-valuetext={Math.ceil(remaining / 1000) + " seconds remaining"}
      />
      <Link className="success-link" to="/login">
        Sign in now <span aria-hidden="true">→</span>
      </Link>
    </section>
  );
}
