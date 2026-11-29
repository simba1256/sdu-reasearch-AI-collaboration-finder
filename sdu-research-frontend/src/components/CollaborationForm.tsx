import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { api, ApiError } from "../api/client";

type Props = { researcherId: number; existingStatus?: "pending" | "accepted" | "declined" };

export default function CollaborationForm({ researcherId, existingStatus }: Props) {
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState<"sent" | "already-sent" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !message.trim()) return;
    setBusy(true);
    setError("");
    try {
      await api("/collaboration-requests", {
        method: "POST",
        body: JSON.stringify({ researcher_id: researcherId, message: message.trim() }),
      });
      setStatus("sent");
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) setStatus("already-sent");
      else setError("We couldn’t send your request. Try again.");
    } finally {
      setBusy(false);
    }
  }

  if (existingStatus) return <Link className="ui-button" to="/requests">
    Request {existingStatus === "pending" ? "sent" : existingStatus}
  </Link>;

  if (status) return <p role="status" className="notice">
    {status === "sent" ? "Collaboration request sent." : "You’ve already sent a request to this researcher."}{" "}
    <Link className="ui-link" to="/requests">View requests</Link>
  </p>;

  return open ? (
    <form className="collaboration-form" onSubmit={send}>
      <label htmlFor="request-message">Tell them what you’d like to work on</label>
      <textarea id="request-message" rows={3} maxLength={1000} value={message} required autoFocus
        onChange={event => setMessage(event.target.value)} />
      {error && <p role="alert" className="form-error">{error}</p>}
      <div className="inline-actions">
        <button type="submit" className="ui-button ui-primary" disabled={busy || !message.trim()}>{busy ? "Sending…" : "Send request"}</button>
        <button type="button" className="ui-button" disabled={busy} onClick={() => { setOpen(false); setError(""); }}>Cancel</button>
      </div>
    </form>
  ) : <button type="button" className="ui-button" onClick={() => setOpen(true)}>Request collaboration</button>;
}
