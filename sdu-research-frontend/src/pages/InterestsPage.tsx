import { useAuth } from "../auth/AuthContext";
import type { User } from "../api/client";
import Header from "../components/Header";
import { api, errorMessage } from "../api/client";
import { useState } from "react";
import { useNavigate } from "react-router";
import "../styles/interests.css";

const interests = [
  "Artificial Intelligence",
  "Machine Learning",
  "Natural Language Processing",
  "Biotechnology",
  "Cybersecurity",
  "Astrophysics",
  "Human–Computer Interaction",
];

export default function InterestsPage() {
  const navigate = useNavigate();
  const { user, setUser } = useAuth();
  const [selected, setSelected] = useState<string[]>(user?.interests ?? []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function toggleInterest(interest: string) {
    setSelected((current) =>
      current.includes(interest)
        ? current.filter((item) => item !== interest)
        : [...current, interest],
    );
  }

  async function finish(interestsToSave: string[]) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      setUser(
        await api<User>("/users/me/interests", {
          method: "PUT",
          body: JSON.stringify({ interests: interestsToSave }),
        }),
      );
      if (user?.onboarding_completed) {
        navigate("/profile", { replace: true });
      } else {
        navigate("/", { replace: true, state: { showEmailVisibilityNotice: true } });
      }
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="interests-page">
      <Header />

      <main className="interests-content">
        <p className="interests-eyebrow">YOUR PROFILE / INTERESTS</p>

        <h1>What do you work on?</h1>
        <p className="interests-subtitle">
          Choose a few areas to shape your starting recommendations. You can
          explore anything later.
        </p>

        <div className="interests-progress" aria-hidden="true">
          <span />
        </div>

        <h2>SELECT YOUR INTERESTS</h2>

        <div className="interest-list">
          {interests.map((interest) => {
            const isSelected = selected.includes(interest);

            return (
              <button
                key={interest}
                type="button"
                className={`interest-chip ${isSelected ? "selected" : ""}`}
                aria-pressed={isSelected}
                onClick={() => toggleInterest(interest)}
              >
                {interest}
              </button>
            );
          })}
        </div>

        <div className="interests-note">
          <strong>Your interests are a starting point, not a limit.</strong>
          <p>
            Looking for collaborators in a new field? Search any research
            question whenever you want.
          </p>
        </div>

        {error && (
          <p role="alert" className="form-error">
            {error}
          </p>
        )}
        <div className="interests-actions">
          <button
            type="button"
            className="interests-continue"
            onClick={() => finish(selected)}
            disabled={busy || selected.length === 0}
          >
            {user?.onboarding_completed ? "Save interests" : "Continue →"}
          </button>

          <button
            type="button"
            className="interests-skip"
            disabled={busy}
            onClick={() => finish([])}
          >
            {user?.onboarding_completed ? "Clear all interests" : "Skip for now"}
          </button>
        </div>
      </main>
    </div>
  );
}

