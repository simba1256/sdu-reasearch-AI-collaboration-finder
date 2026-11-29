import { useNavigate } from "react-router";
import { api, errorMessage, type AuthResult } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { useState, type FormEvent } from "react";
import "../styles/auth.css";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");

  const navigate = useNavigate();
  const { authenticate } = useAuth();
  const [busy, setBusy] = useState(false);
  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await api<AuthResult>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      authenticate(result);
      navigate(result.user.onboarding_completed ? "/" : "/interests", {
        replace: true,
      });
    } catch (error) {
      setMessage(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="register-page">
      <section className="register-intro">
        <div className="register-brand">SDU RESEARCH</div>

        <div className="register-intro-content">
          <h1>
            Good research
            <br />
            starts with a
            <br />
            conversation.
          </h1>
          <p>Welcome back. Your next collaboration could start today.</p>
        </div>

        <div className="register-intro-footer">
          A space for curious minds across disciplines.
        </div>
      </section>

      <section className="register-content">
        <div className="register-form-wrapper">
          <h2>Welcome back</h2>
          <p className="register-description">
            Sign in to continue exploring research opportunities.
          </p>

          <form onSubmit={handleSubmit}>
            <label htmlFor="loginEmail">Email</label>
            <input
              id="loginEmail"
              type="email"
              placeholder="jane.doe@sdu.edu.kz"
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              required
            />

            <label htmlFor="loginPassword">Password</label>
            <input
              id="loginPassword"
              type="password"
              placeholder="Enter your password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />

            <button type="submit" disabled={busy}>
              Sign in
            </button>
          </form>
          {message && (
            <p role="alert" className="form-error">
              {message}
            </p>
          )}

          <p className="register-signin">
            Don&apos;t have an account? <a href="/register">Create one →</a>
          </p>
        </div>
      </section>
    </main>
  );
}
