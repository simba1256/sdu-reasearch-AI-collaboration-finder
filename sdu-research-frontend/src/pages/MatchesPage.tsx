import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import Header from "../components/Header";
import { api, type Researcher } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { getMatches, type MatchOptions } from "../api/matches";

export default function MatchesPage() {
  const { user } = useAuth();
  const [sessionId, setSessionId] = useState(() => {
    const value = sessionStorage.getItem("feedbackSession") || crypto.randomUUID();
    sessionStorage.setItem("feedbackSession", value);
    return value;
  });
  const [refresh, setRefresh] = useState(0);
  const [mode, setMode] = useState<MatchOptions["mode"]>(() =>
    sessionStorage.getItem("matchMode") === "complementary" ? "complementary" : "similar",
  );
  const [scope, setScope] = useState<"all" | "local">(() =>
    sessionStorage.getItem("matchScope") === "local" ? "local" : "all",
  );
  const researchQuery = sessionStorage.getItem("researchQuery") || "";
  const ideaRef = useRef<HTMLParagraphElement>(null);
  const [ideaExpanded, setIdeaExpanded] = useState(false);
  const [ideaOverflows, setIdeaOverflows] = useState(false);
  const [researchers, setResearchers] = useState<Researcher[]>([]);
  const [loading, setLoading] = useState(Boolean(researchQuery));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [reviewed, setReviewed] = useState(() => sessionStorage.getItem("reviewedMatchSession") === sessionId);
  const userId = user?.id;

  useEffect(() => {
    const idea = ideaRef.current;
    if (!idea) return;

    const measure = () => {
      const lineHeight = Number.parseFloat(getComputedStyle(idea).lineHeight);
      setIdeaOverflows(idea.scrollHeight > lineHeight * 4 + 1);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(idea);
    return () => observer.disconnect();
  }, [researchQuery]);

  useEffect(() => {
    if (!researchQuery || userId === undefined) return;
    const controller = new AbortController();
    getMatches(userId, { text: researchQuery, mode, min_score: 0.1, scope, session_id: sessionId }, controller.signal)
      .then(rows => {
        if (!controller.signal.aborted) setResearchers(rows);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setResearchers([]);
          setError("We couldn’t load your matches. Try again.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [researchQuery, mode, scope, sessionId, refresh, userId]);

  const [researcher] = researchers;
  const explanation = researcher?.whyRecommended.split(". Session feedback adjustment:")[0];
  const areas = researcher ? [...new Set([...researcher.areas, ...researcher.expertiseTags.map(t => t.tag)])] : [];

  function resetFeedback() {
    const value = crypto.randomUUID();
    sessionStorage.setItem("feedbackSession", value);
    setSessionId(value);
    sessionStorage.removeItem("reviewedMatchSession");
    setReviewed(false);
    setMessage("");
    setError("");
    setLoading(true);
  }

  async function decide(decision: "pass" | "connect") {
    if (busy || loading || !researcher) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const rows = await api<Researcher[]>(`/matches/${researcher.id}/decision`, {
        method: "PUT",
        body: JSON.stringify({ decision, text: researchQuery, scope, mode, min_score: 0.1, session_id: sessionId }),
      });
      setResearchers(rows);
      sessionStorage.setItem("reviewedMatchSession", sessionId);
      setReviewed(true);
      if (decision === "connect") setMessage(`${researcher.name} added to Saved.`);
    } catch {
      setError("We couldn’t update your matches. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="matches-page">
      <Header />
      {!researchQuery ? (
        <main className="page-status matches-empty-query">
          <h1>Find collaborators</h1>
          <p>Enter a research idea to see who could help.</p>
          <Link className="ui-button ui-primary" to="/">Start a search</Link>
        </main>
      ) : (
        <main className="matches-layout">
          <aside className="matches-sidebar">
            <h1 className="matches-label">Your research idea</h1>
            <p
              ref={ideaRef}
              id="matches-research-idea"
              className={ideaExpanded ? "matches-idea" : "matches-idea matches-idea-preview"}
            >
              {researchQuery}
            </p>
            {ideaOverflows && (
              <button
                type="button"
                className="ui-text-button matches-idea-toggle"
                aria-expanded={ideaExpanded}
                aria-controls="matches-research-idea"
                onClick={() => setIdeaExpanded(expanded => !expanded)}
              >
                {ideaExpanded ? "Show less" : "Show full idea"}
              </button>
            )}
            <div className="matches-sidebar-divider" />
            <label htmlFor="match-mode">Find researchers with</label>
            <select id="match-mode" className="match-mode" value={mode} disabled={busy || loading} onChange={e => {
              const nextMode = e.target.value as MatchOptions["mode"];
              sessionStorage.setItem("matchMode", nextMode);
              setMode(nextMode);
              setMessage("");
              setLoading(true);
              setError("");
            }}>
              <option value="similar">Similar expertise</option>
              <option value="complementary">Complementary expertise</option>
            </select>
            <label htmlFor="match-scope">Search scope</label>
            <select id="match-scope" className="match-mode" value={scope} disabled={busy || loading} onChange={e => {
              const nextScope = e.target.value === "local" ? "local" : "all";
              sessionStorage.setItem("matchScope", nextScope);
              setScope(nextScope);
              setResearchers([]);
              setMessage("");
              setLoading(true);
              setError("");
            }}>
              <option value="all">All Researchers</option>
              <option value="local">SDU Only</option>
            </select>
            <div className="match-sidebar-links">
              <Link className="ui-link" to="/researchers">Browse researchers <span aria-hidden="true">→</span></Link>
              <Link className="ui-link" to="/history">Recommendation history</Link>
            </div>
          </aside>

          <section className="matches-main">
            <div className="matches-heading">
              <h2>Potential collaborators</h2>
              {!loading && researchers.length > 0 && <span>{researchers.length} to review</span>}
            </div>
            {loading && <p role="status" className="notice">Finding collaborators…</p>}
            {message && <p role="status" className="notice">{message} <Link className="ui-link" to="/connections">View saved</Link></p>}
            {error && (
              <div role="alert" className="form-error">
                <p>{error}</p>
                {!researcher && <button className="ui-button" onClick={() => {
                  setError("");
                  setLoading(true);
                  setRefresh(value => value + 1);
                }}>Try again</button>}
              </div>
            )}
            {!loading && researcher && (
              <>
                <article className="researcher-card">
                  <div className="researcher-card-top">
                    <div className="researcher-avatar" aria-hidden="true">{researcher.initials}</div>
                    <div className="researcher-identity">
                      <h3>{researcher.name}</h3>
                      {!researcher.canImportPublications && researcher.department && <p>{researcher.department}</p>}
                    </div>
                    <div className="researcher-score">
                      <strong>{researcher.match}<span> / 100</span></strong>
                      <span>Match score</span>
                    </div>
                  </div>
                  {areas.length > 0 && <div className="researcher-section">
                    <h4>Research areas</h4>
                    <div className="researcher-tags">{areas.map(area => <span key={area}>{area}</span>)}</div>
                  </div>}
                  {researcher.publications.length > 0 && <div className="researcher-section">
                    <h4>Selected publications</h4>
                    {researcher.publications.slice(0, 3).map((publication, index) => (
                      <div className="researcher-publication" key={`${publication.title}-${index}`}>
                        <strong>{publication.title}</strong>
                        <span>{[publication.year, publication.journal || publication.source].filter(Boolean).join(" · ")}</span>
                      </div>
                    ))}
                  </div>}
                  <div className="researcher-why">
                    <h4>Why this match?</h4>
                    <p>{explanation?.startsWith("Text similarity only")
                      ? "Their profile or publications use terms related to your research idea."
                      : explanation}</p>
                  </div>
                </article>

                <div className="matches-actions">
                  <button className="ui-button matches-pass" disabled={busy} onClick={() => void decide("pass")}>Skip</button>
                  <Link className="ui-button matches-profile" to={`/researchers/${researcher.id}`} state={{ from: "matches" }}>View profile</Link>
                  <button className="ui-button ui-primary" disabled={busy} onClick={() => void decide("connect")}>Save collaborator</button>
                </div>
                {busy && <p role="status" className="matches-working">Updating matches…</p>}
                {reviewed && !busy && <button className="ui-text-button matches-working" onClick={resetFeedback}>Review matches again</button>}
              </>
            )}
            {!researcher && !loading && !error && (
              <div className="matches-empty">
                <h3>{reviewed ? "No more matches to review" : "No matches found"}</h3>
                {!reviewed && <p>{mode === "complementary" ? "Add your expertise to your profile or try a more specific research idea." : "Try a more specific research idea or find researchers in the directory."}</p>}
                <div className="matches-empty-actions">
                  <Link className="ui-button ui-primary" to={reviewed ? "/connections" : "/"}>{reviewed ? "View saved" : "Try another search"}</Link>
                  {reviewed ? <button className="ui-button" onClick={resetFeedback}>Review matches again</button>
                    : mode === "complementary" ? <Link className="ui-button" to="/profile">Update my profile</Link>
                      : <Link className="ui-button" to="/researchers">Browse researchers</Link>}
                </div>
              </div>
            )}
          </section>
        </main>
      )}
    </div>
  );
}
