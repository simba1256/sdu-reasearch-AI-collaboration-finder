import Header from "../components/Header";
import { api, errorMessage } from "../api/client";
import {
  useEffect,
  useRef,
  useState,
  type ClipboardEvent,
  type FormEvent,
} from "react";
import { Link, useLocation, useNavigate } from "react-router";

const MAX_IDEA_LENGTH = 2000;

const examples = [
  "NLP for healthcare",
  "Satellite imaging + climate",
  "Explainable AI in education",
];

export default function HomePage() {
  const navigate = useNavigate();
  const { state } = useLocation();
  const showEmailVisibilityNotice = state?.showEmailVisibilityNotice === true;
  const ideaInput = useRef<HTMLTextAreaElement>(null);

  const [query, setQuery] = useState("");
  const [history, setHistory] = useState<
    { id: number; text: string; created_at: string }[]
  >([]);
  const [analysis, setAnalysis] = useState<{
    expertiseTags: { tag: string }[];
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pasteWarning, setPasteWarning] = useState("");

  useEffect(() => {
    if (showEmailVisibilityNotice) window.scrollTo(0, 0);
  }, [showEmailVisibilityNotice]);

  useEffect(() => {
    let active = true;

    api<typeof history>("/research-queries")
      .then((data) => {
        if (active) setHistory(data);
      })
      .catch(() => {});

    return () => {
      active = false;
    };
  }, []);

  function updateQuery(text: string) {
    setQuery(text);
    setAnalysis(null);
    setPasteWarning("");
  }

  function handleIdeaPaste(event: ClipboardEvent<HTMLTextAreaElement>) {
    const field = event.currentTarget;
    const pastedText = event.clipboardData
      .getData("text/plain")
      .replace(/\r\n?/g, "\n");

    const selectedLength = field.selectionEnd - field.selectionStart;
    const nextLength = field.value.length - selectedLength + pastedText.length;
    const excess = nextLength - MAX_IDEA_LENGTH;

    if (excess > 0) {
      event.preventDefault();
      const unit = excess === 1 ? "character" : "characters";
      setPasteWarning(
        `The text was not pasted. Shorten it by ${excess} ${unit} and try again.`,
      );
    }
  }

  async function previewNlp() {
    setBusy(true);
    setError("");

    try {
      setAnalysis(
        await api("/nlp/analyze", {
          method: "POST",
          body: JSON.stringify({ text: query.trim() }),
        }),
      );
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  function showResults(text: string) {
    sessionStorage.setItem("researchQuery", text);
    sessionStorage.removeItem("matchMode");
    sessionStorage.removeItem("feedbackSession");
    sessionStorage.removeItem("reviewedMatchSession");
    navigate("/matches");
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;

    setBusy(true);
    setError("");

    try {
      const text = query.trim();
      await api("/research-queries", {
        method: "POST",
        body: JSON.stringify({ text }),
      });
      showResults(text);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="home-page">
      <Header />

      {showEmailVisibilityNotice && (
        <section className="home-email-notice" aria-label="Email visibility">
          <div role="status">
            <strong>Choose who can see your email</strong>
            <p>Share your email with signed-in researchers if you want them to contact you directly. You can use collaboration requests with your email hidden.</p>
          </div>
          <Link className="ui-button ui-primary" to="/profile#profile-contact-email" replace>
            Set email visibility
          </Link>
          <button className="ui-button home-email-dismiss" type="button" aria-label="Dismiss email notice"
            onClick={() => navigate("/", { replace: true })}>
            <span aria-hidden="true">×</span>
          </button>
        </section>
      )}

      <main className="home-content">
        <h1>Find research collaborators</h1>

        <p className="home-description">
          Describe your research idea to find people with relevant expertise.
        </p>

        <form className="research-form" onSubmit={handleSubmit}>
          <label htmlFor="researchQuery" className="visually-hidden">
            What do you want to research?
          </label>

          <textarea
            id="researchQuery"
            ref={ideaInput}
            placeholder="What do you want to research?"
            value={query}
            onChange={(event) => updateQuery(event.target.value)}
            onPaste={handleIdeaPaste}
            minLength={3}
            maxLength={MAX_IDEA_LENGTH}
            aria-describedby={
              pasteWarning
                ? "researchQueryLimit researchQueryPasteWarning"
                : "researchQueryLimit"
            }
            required
          />

          {pasteWarning && (
            <p
              id="researchQueryPasteWarning"
              className="form-error"
              role="alert"
            >
              {pasteWarning}
            </p>
          )}

          <div className="research-form-footer">
            <span id="researchQueryLimit">
              {query.length} / {MAX_IDEA_LENGTH} characters
            </span>
            <button type="submit" disabled={busy}>
              Find collaborators →
            </button>
          </div>
        </form>

        {error && (
          <p role="alert" className="form-error">
            {error}
          </p>
        )}

        <button
          className="ui-button home-topic-button"
          type="button"
          disabled={busy || query.trim().length < 3}
          onClick={() => void previewNlp()}
        >
          Preview research topics
        </button>

        {analysis && (
          <div className="notice">
            <strong>Recognized topics</strong>
            <p>
              {analysis.expertiseTags.map((tag) => tag.tag).join(" · ") ||
                "No specific research topics found."}
            </p>
          </div>
        )}

        <div className="home-examples">
          <span>Try an example</span>

          {examples.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => updateQuery(example)}
            >
              {example}
            </button>
          ))}
        </div>

        {history.length > 0 && (
          <section className="recent-searches">
            <h2>Recent research ideas</h2>
            {history.slice(0, 5).map((item) => (
              <div key={item.id}>
                <button
                  className="ui-text-button"
                  type="button"
                  onClick={() => showResults(item.text)}
                >
                  {item.text} <span aria-hidden="true">→</span>
                </button>
                <button
                  className="ui-button"
                  type="button"
                  aria-label={`Edit ${item.text}`}
                  onClick={() => {
                    updateQuery(item.text);
                    setError("");
                    ideaInput.current?.focus();
                  }}
                >
                  Edit
                </button>
              </div>
            ))}
          </section>
        )}
      </main>
    </div>
  );
}
