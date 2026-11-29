import { useEffect, useState } from "react";
import { Link } from "react-router";
import Header from "../components/Header";
import { api, ApiError } from "../api/client";

type RequestStatus = "pending" | "accepted" | "declined";
type CollaborationRequest = {
  id: number;
  direction: "received" | "sent";
  name: string;
  message: string;
  status: RequestStatus;
  createdAt: string;
};
const labels = { pending: "Pending", accepted: "Accepted", declined: "Declined" };

export default function CollaborationRequestsPage() {
  const [items, setItems] = useState<CollaborationRequest[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    api<CollaborationRequest[]>("/collaboration-requests")
      .then(rows => { if (active) setItems(rows); })
      .catch(() => { if (active) setError("We couldn’t load your requests."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [reload]);

  function refresh() {
    setLoading(true);
    setError("");
    setReload(value => value + 1);
  }

  async function respond(id: number, status: "accepted" | "declined") {
    setBusy(id);
    setError("");
    try {
      await api(`/collaboration-requests/${id}`, { method: "PUT", body: JSON.stringify({ status }) });
      setItems(previous => previous?.map(item => item.id === id ? { ...item, status } : item) ?? null);
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        refresh();
      } else {
        setError("We couldn’t update this request. Try again.");
      }
    } finally {
      setBusy(null);
    }
  }

  return <><Header /><main className="directory academic-page stories-page">
    <div className="directory-heading"><h1>Collaboration requests</h1></div>
    {loading && <p role="status">Loading requests…</p>}
    {error && <div role="alert" className="form-error">{error} <button className="ui-text-button" onClick={refresh}>Reload requests</button></div>}
    {items !== null && (["received", "sent"] as const).map(direction => {
      const group = items.filter(item => item.direction === direction);
      return <section className="stories-section" key={direction}>
        <h2>{direction === "received" ? "Received" : "Sent"}</h2>
        {group.length === 0 ? <div className="directory-empty">
          <p>{direction === "received" ? "No requests received yet." : "You haven’t sent any requests yet."}</p>
          {direction === "sent" && <Link className="ui-button" to="/researchers">Browse researchers</Link>}
        </div> : group.map(item => <article className="researcher-card request-card" key={item.id}>
          <div className="page-title-row">
            <h3>{item.name}</h3>
            <span className={`badge request-status request-${item.status}`}>{labels[item.status]}</span>
          </div>
          <p className="request-message">{item.message}</p>
          <time className="muted" dateTime={item.createdAt}>{new Date(item.createdAt).toLocaleDateString()}</time>
          {direction === "received" && item.status === "pending" && <div className="inline-actions">
            <button className="ui-button ui-primary" disabled={busy !== null || loading} onClick={() => void respond(item.id, "accepted")}>Accept</button>
            <button className="ui-button" disabled={busy !== null || loading} onClick={() => void respond(item.id, "declined")}>Decline</button>
          </div>}
        </article>)}
      </section>;
    })}
  </main></>;
}
