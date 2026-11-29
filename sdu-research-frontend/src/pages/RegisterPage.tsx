import { api, errorMessage, type AuthResult } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { useState, type FormEvent } from "react";
import "../styles/auth.css";
import { useNavigate } from "react-router";

export default function RegisterPage() {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const navigate = useNavigate();

  const { authenticate } = useAuth();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await api<AuthResult>("/auth/register", {
        method: "POST",
        body: JSON.stringify({ full_name: fullName.trim(), email, password }),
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
          <p>Find people who see your question from a different angle.</p>
        </div>

        <div className="register-intro-footer">
          A space for curious minds across disciplines.
        </div>
      </section>

      <section className="register-content">
        <div className="register-form-wrapper">
          <h2>Create an account</h2>
          <p className="register-description">
            Join the research network with your full name, SDU email, and password.
          </p>

          <form onSubmit={handleSubmit}>
            <label htmlFor="fullName">Full name</label>
            <input
              id="fullName"
              type="text"
              placeholder="Jane Doe"
              autoComplete="name"
              value={fullName}
              onChange={(event) => setFullName(event.target.value)}
              required
            />

            <label htmlFor="email">SDU email</label>
            <input
              id="email"
              type="email"
              placeholder="jane.doe@sdu.edu.kz"
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              required
            />

            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              placeholder="At least 8 characters"
              autoComplete="new-password"
              minLength={8}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />

            <button type="submit" disabled={busy}>
              Sign up
            </button>
          </form>
          {message && (
            <p role="alert" className="form-error">
              {message}
            </p>
          )}

          <p className="register-signin">
            Already have an account? <a href="/login">Sign in →</a>
          </p>
        </div>
      </section>
    </main>
  );
}

