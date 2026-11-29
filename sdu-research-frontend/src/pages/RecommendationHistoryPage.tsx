import { useEffect, useState } from "react";
import { Link } from "react-router";
import Header from "../components/Header";
import { api } from "../api/client";

type Review = { id: number; researcherId: number; name: string; decision: "connect" | "pass"; researchIdea: string | null; reviewedAt: string | null };
type History = { items: Review[]; hasMore: boolean };

export default function RecommendationHistoryPage() {
  const [data, setData] = useState<History | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [offset, setOffset] = useState(0);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    api<History>(`/recommendation-history?offset=${offset}`)
      .then(page => {
        if (active) setData(previous => ({ ...page, items: offset ? [...(previous?.items ?? []), ...page.items] : page.items }));
      })
      .catch(() => { if (active) setError(true); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [offset, retry]);

  return <><Header /><main className="directory academic-page stories-page">
    <div className="directory-heading">
      <h1>Recommendation history</h1>
      <p>Revisit researchers you saved or skipped in Matches.</p>
    </div>
    {error && <div role="alert" className="form-error">We couldn’t load your history. <button className="ui-text-button" onClick={() => {
      setError(false); setLoading(true); setRetry(value => value + 1);
    }}>Try again</button></div>}
    {loading && <p role="status">Loading history…</p>}
    {data?.items.length === 0 && <div className="directory-empty">
      <p>Your history will appear after you review your first match.</p>
      <Link className="ui-button ui-primary" to="/">Find collaborators</Link>
    </div>}
    {!!data?.items.length && <ul className="history-list">
      {data.items.map(item => <li className="history-item" key={item.id}>
        <div>
          <Link className="ui-link" to={`/researchers/${item.researcherId}`} state={{ from: "history" }}>{item.name}</Link>
          {item.researchIdea && <p className="muted">{item.researchIdea}</p>}
        </div>
        <div className="history-meta">
          <span className="badge">{item.decision === "connect" ? "Saved from Matches" : "Skipped"}</span>
          {item.reviewedAt && <time className="muted" dateTime={item.reviewedAt}>{new Date(item.reviewedAt).toLocaleDateString()}</time>}
        </div>
      </li>)}
    </ul>}
    {data?.hasMore && !error && <button className="ui-button" disabled={loading} onClick={() => {
      setLoading(true); setOffset(data.items.length);
    }}>Load more</button>}
  </main></>;
}
