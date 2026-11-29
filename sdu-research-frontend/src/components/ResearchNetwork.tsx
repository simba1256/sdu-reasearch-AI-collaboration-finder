import { useState } from "react";
import { Link } from "react-router";
import { api } from "../api/client";

type TopicGroup = { topic: string; researchers: { id: number; name: string }[] };

export default function ResearchNetwork({ id, name }: { id: number; name: string }) {
  const [groups, setGroups] = useState<TopicGroup[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  async function load() {
    setLoading(true);
    setError(false);
    try {
      setGroups(await api<TopicGroup[]>(`/researchers/${id}/network`));
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }

  return <section className="research-network">
    <h3>Research network</h3>
    {groups === null ? <>
      <button className="ui-button" disabled={loading} onClick={() => void load()}>{loading ? "Finding related researchers…" : error ? "Try again" : "Show related researchers"}</button>
      {error && <p role="alert" className="form-error">We couldn’t load the research network.</p>}
    </> : groups.length === 0 ? (
      <p role="status">No other researchers in the directory share a listed topic yet.</p>
    ) : <>
      <p className="muted">These researchers share research topics with {name}.</p>
      <div className="network-root">{name}</div>
      <ul className="network-topics">
        {groups.map(group => <li key={group.topic}>
          <strong className="network-topic">{group.topic}</strong>
          <ul className="network-people">
            {group.researchers.map(person => <li key={person.id}>
              <Link className="ui-link" to={`/researchers/${person.id}`} state={{ from: "network", researcherId: id, researcherName: name }}>{person.name}</Link>
            </li>)}
          </ul>
        </li>)}
      </ul>
    </>}
  </section>;
}
