import { Link, useNavigate } from "react-router-dom";
import { useState, type ComponentProps, type ReactNode } from "react";
import { useForm, type UseFormRegisterReturn } from "react-hook-form";
import { createUser } from "../api/users";
import { signIn } from "../api/auth";
import { RegistrationSuccess } from "./RegistrationSuccess";
import { passwordHint, validateNewPassword } from "../validation/password";

type AccountValues = {
  fullName: string;
  company: string;
  email: string;
  password: string;
};

type FieldProps = Pick<
  ComponentProps<"input">,
  "autoComplete" | "type" | "placeholder"
> & {
  registration: UseFormRegisterReturn;
  error?: string;
  feedback?: string;
  hint?: string;
  label: string;
  children?: ReactNode;
};

function Field({ registration, label, error, feedback, hint, children, ...input }: FieldProps) {
  const { name } = registration;
  return (
    <div className="field">
      <label htmlFor={name}>{label}</label>
      <div className="input-wrap">
        <input
          {...input}
          {...registration}
          id={name}
          required
          aria-invalid={Boolean(error)}
          aria-describedby={[hint && name + "-hint", (error || feedback) && name + "-error"].filter(Boolean).join(" ") || undefined}
        />
        {children}
      </div>
      {hint && <p id={name + "-hint"} className="text-sm text-neutral-600">{hint}</p>}
      <p id={name + "-error"} className="field-error" aria-live="polite">{error || feedback}</p>
    </div>
  );
}

export function AccountForm({ mode }: { mode: "login" | "register" }) {
  const navigate = useNavigate();
  const isLogin = mode === "login";
  const [visible, setVisible] = useState(false);
  const [created, setCreated] = useState(false);
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<AccountValues>({
    shouldUnregister: true,
  });

  const onSubmit = async ({ fullName, company, email, password }: AccountValues) => {
    try {
      if (isLogin) {
        if (await signIn(email.trim(), password)) navigate("/projects", { replace: true });
        else setError("root.service", { message: "Incorrect email or password." });
        return;
      }
      const result = await createUser({ name: fullName.trim(), company: company.trim(), email: email.trim(), password });
      if (!result.created) {
        setError(result.field, { message: result.message }, { shouldFocus: true });
        return;
      }
      reset();
      setCreated(true);
    } catch {
      setError("root.service", { message: isLogin ? "Couldn’t sign in. Please try again." : "Couldn’t confirm registration. Please try again." });
    }
  };

  if (created) {
    return <RegistrationSuccess />;
  }

  return (
    <section className="signup" aria-labelledby="account-title">
      <h1 id="account-title">
        {isLogin ? (
          <>
            Welcome
            <br />
            <em>back.</em>
          </>
        ) : (
          <>
            Create your
            <br />
            <em>account.</em>
          </>
        )}
      </h1>
      <p className="intro">
        {isLogin
          ? "Sign in to your estimator workspace."
          : "Set up your estimator profile to start a CCTV project."}
      </p>
      <form noValidate onSubmit={handleSubmit(onSubmit)}>
        {!isLogin && (
          <div className="field-pair">
            <Field
              registration={register("fullName", {
                required: "Enter your full name.",
                setValueAs: (value: string) => value.trim(),
                maxLength: { value: 100, message: "Use up to 100 characters." },
              })}
              error={errors.fullName?.message}
              label="Full name"
              autoComplete="name"
              placeholder="King Peter"
            />
            <Field
              registration={register("company", {
                required: "Enter your company name.",
                setValueAs: (value: string) => value.trim(),
                maxLength: { value: 255, message: "Use up to 255 characters." },
              })}
              error={errors.company?.message}
              label="Company or integrator"
              autoComplete="organization"
              placeholder="Company name"
            />
          </div>
        )}
        <Field
          registration={register("email", {
            required: "Enter your work email.",
            maxLength: isLogin ? undefined : { value: 255, message: "Use up to 255 characters." },
            validate: (value) => {
              const input = document.createElement("input");
              input.type = "email";
              input.value = value;
              return input.validity.valid || "Enter a valid email address.";
            },
          })}
          error={errors.email?.message}
          label="Work email"
          type="email"
          autoComplete={isLogin ? "username" : "email"}
          placeholder="you@company.com"
        />
        <Field
          registration={register("password", {
            required: "Enter your password.",
            validate: isLogin ? undefined : validateNewPassword,
          })}
          error={errors.password?.message}
          feedback={isLogin ? errors.root?.service?.message : undefined}
          hint={isLogin ? undefined : passwordHint}
          label="Password"
          type={visible ? "text" : "password"}
          autoComplete={isLogin ? "current-password" : "new-password"}
          placeholder={
            isLogin ? "Enter your password" : "Create a password"
          }
        >
          <button
            className="visibility"
            type="button"
            aria-label={visible ? "Hide password" : "Show password"}
            onClick={() => setVisible(!visible)}
          >
            {visible ? "Hide" : "Show"}
          </button>
        </Field>
        <button className="submit" type="submit" disabled={isSubmitting}>
          {isLogin ? "Sign in" : isSubmitting ? "Creating account…" : "Create account"}{" "}
          <span aria-hidden="true">↗</span>
        </button>
      </form>
      <p className="signin">
        {isLogin ? "New to SpecPlan?" : "Already have an account?"}{" "}
        <Link to={isLogin ? "/signup" : "/login"}>
          {isLogin ? "Create an account" : "Sign in"}
        </Link>
      </p>
      {!isLogin && <p role="status" className="notice">
        {errors.root?.service?.message}
      </p>}
    </section>
  );
}
