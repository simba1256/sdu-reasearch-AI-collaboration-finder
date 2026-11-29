import Header from "../components/Header";
import { api, errorMessage } from "../api/client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";

const examples = [
  "NLP for healthcare",
  "Satellite imaging + climate",
  "Explainable AI in education",
];

export default function HomePage() {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const ideaInput = useRef<HTMLTextAreaElement>(null);
  const [history, setHistory] = useState<{ id: number; text: string; created_at: string }[]>([]);
  const [analysis, setAnalysis] = useState<{ expertiseTags: { tag: string }[] } | null>(null);
  useEffect(() => { let active = true; api<typeof history>('/research-queries').then(data => { if (active) setHistory(data); }).catch(() => {}); return () => { active = false; }; }, []);
  async function previewNlp() {
    setBusy(true); setError('');
    try { setAnalysis(await api('/nlp/analyze', { method: 'POST', body: JSON.stringify({ text: query.trim() }) })); }
    catch (e) { setError(errorMessage(e)); }
    finally { setBusy(false); }
  }

  function showResults(text: string) {
    sessionStorage.setItem("researchQuery", text);
    sessionStorage.removeItem("matchMode");
    sessionStorage.removeItem("feedbackSession");
    sessionStorage.removeItem("reviewedMatchSession");
    navigate("/matches");
  }

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await api("/research-queries", {
        method: "POST",
        body: JSON.stringify({ text: query.trim() }),
      });
      showResults(query.trim());
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="home-page">
      <Header />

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
            onChange={(event) => { setQuery(event.target.value); setAnalysis(null); }}
            minLength={3}
            maxLength={2000}
            required
          />

          <div className="research-form-footer">
            <span>Try a detailed question or a few keywords</span>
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

        <button className="ui-button home-topic-button" type="button" disabled={busy || query.trim().length < 3} onClick={() => void previewNlp()}>Preview research topics</button>
        {analysis && <div className="notice"><strong>Recognized topics</strong><p>{analysis.expertiseTags.map(t => t.tag).join(' · ') || 'No specific research topics found.'}</p></div>}
        <div className="home-examples">
          <span>Try an example</span>

          {examples.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => { setQuery(example); setAnalysis(null); }}
            >
              {example}
            </button>
          ))}
        </div>

        {history.length > 0 && <section className="recent-searches">
          <h2>Recent research ideas</h2>
          {history.slice(0, 5).map(item => <div key={item.id}>
            <button className="ui-text-button" type="button" onClick={() => showResults(item.text)}>{item.text} <span aria-hidden="true">→</span></button>
            <button className="ui-button" type="button" aria-label={`Edit ${item.text}`} onClick={() => {
              setQuery(item.text);
              setAnalysis(null);
              setError("");
              ideaInput.current?.focus();
            }}>Edit</button>
          </div>)}
        </section>}
      </main>
    </div>
  );
}
