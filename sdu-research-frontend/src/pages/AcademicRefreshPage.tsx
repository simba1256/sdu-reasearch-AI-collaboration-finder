import { useEffect, useState } from "react";
import Header from "../components/Header";
import { api } from "../api/client";

type Refreshable = { id: number; name: string; orcid: string; lastRefreshedAt: string | null };

export default function AcademicRefreshPage() {
  const [rows, setRows] = useState<Refreshable[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    api<Refreshable[]>("/admin/academic-refresh")
      .then(data => { if (active) setRows(data); })
      .catch(() => { if (active) setError("We couldn’t load the list of ORCID profiles."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [reload]);

  async function refresh(profile: Refreshable) {
    setBusy(profile.id);
    setError("");
    setMessage("");
    try {
      const result = await api<{ importedCount: number; partial: boolean }>(`/admin/academic-refresh/${profile.id}`, { method: "POST" });
      const count = result.importedCount;
      setMessage(`${profile.name} · ${count} ${count === 1 ? "publication" : "publications"} retrieved.${result.partial ? " Some details are unavailable." : ""}`);
      setReload(value => value + 1);
    } catch {
      setError(`We couldn’t refresh ORCID publications for ${profile.name}. Existing publications are still available.`);
    } finally {
      setBusy(null);
    }
  }

  return <><Header /><main className="directory academic-page stories-page">
    <div className="directory-heading">
      <h1>Refresh publications</h1>
      <p>Retrieve public publications from ORCID for a researcher in the directory.</p>
    </div>
    {loading && <p role="status">Loading ORCID profiles…</p>}
    {message && <p role="status" className="notice">{message}</p>}
    {error && <div className="form-error" role="alert">{error}
      {!rows && <button className="ui-text-button" onClick={() => {
        setLoading(true); setError(""); setReload(value => value + 1);
      }}>Try again</button>}
    </div>}
    {rows?.length === 0 && <p>No researchers have an ORCID iD yet.</p>}
    {!!rows?.length && <ul className="history-list">
      {rows.map(row => <li className="history-item" key={row.id}>
        <div>
          <strong>{row.name}</strong>
          <p className="muted">ORCID {row.orcid}</p>
          <p className="muted">{row.lastRefreshedAt ? `Last refreshed ${new Date(row.lastRefreshedAt).toLocaleString()}` : "No refresh yet"}</p>
        </div>
        <button className="ui-button" disabled={busy !== null} onClick={() => void refresh(row)}>
          {busy === row.id ? "Refreshing…" : "Refresh publications"}
        </button>
      </li>)}
    </ul>}
  </main></>;
}
