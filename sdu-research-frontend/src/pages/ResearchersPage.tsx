import { useEffect, useState, type FormEvent } from 'react';
import { Link, useLocation, useParams } from 'react-router';
import Header from '../components/Header';
import CollaborationForm from '../components/CollaborationForm';
import ResearchNetwork from '../components/ResearchNetwork';
import { api, ApiError, type Researcher } from '../api/client';

const filterLabels = {
  name: 'Name',
  department: 'Department',
  research_area: 'Research area',
  institution: 'Institution',
  expertise: 'Expertise',
};
type Filter = keyof typeof filterLabels;
type FilterOptions = Record<Filter, string[]>;
const filterKeys = Object.keys(filterLabels) as Filter[];
const emptyOptions: FilterOptions = { name: [], department: [], research_area: [], institution: [], expertise: [] };
const emptyFilters = { name: '', department: '', research_area: '', institution: '', expertise: '' };
const pageSize = 100;

export default function ResearchersPage({ saved = false }: { saved?: boolean }) {
  const { id } = useParams();
  return <ResearcherContent key={id ?? (saved ? 'saved' : 'directory')} id={id} saved={saved} />;
}

function ResearcherContent({ id, saved }: { id?: string; saved: boolean }) {
  const { state } = useLocation();
  const directory = !id && !saved;
  const [options, setOptions] = useState<FilterOptions>(emptyOptions);
  const [optionsError, setOptionsError] = useState(false);
  const [optionsVersion, setOptionsVersion] = useState(0);
  const [optionsLoading, setOptionsLoading] = useState(true);
  const [retry, setRetry] = useState(0);
  const [rows, setRows] = useState<Researcher[]>([]);
  const [filters, setFilters] = useState(emptyFilters);
  const [discoveryRows, setDiscoveryRows] = useState<Researcher[] | null>(null);
  const [discoveryQuery, setDiscoveryQuery] = useState('');
  const [discovering, setDiscovering] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const [error, setError] = useState('');
  const [loadError, setLoadError] = useState('');
  const [message, setMessage] = useState<{ text: string; saved?: boolean } | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<{ id: number; action: 'save' | 'remove' | 'import' | 'more' } | null>(null);
  const [justSaved, setJustSaved] = useState<number[]>([]);
  const { name, ...fieldFilters } = filters;
  const directoryPath = '/researchers?' + new URLSearchParams({
    q: name, ...fieldFilters, exact_filters: 'true', limit: String(pageSize),
  });
  const source = id ? `/researchers/${id}` : saved ? '/connections' : directoryPath;
  const back = state?.from === 'matches' ? { to: '/matches', label: 'Matches' }
    : state?.from === 'saved' ? { to: '/connections', label: 'Saved collaborators' }
    : state?.from === 'history' ? { to: '/history', label: 'Recommendation history' }
    : state?.from === 'network' ? { to: `/researchers/${state.researcherId}`, label: state.researcherName }
    : { to: '/researchers', label: 'Researchers' };

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      setLoading(true);
      setLoadError('');
      api<Researcher | Researcher[]>(source)
        .then(data => {
          if (!active) return;
          setRows(Array.isArray(data) ? data : [data]);
          setHasMore(directory && Array.isArray(data) && data.length === pageSize);
        })
        .catch(e => {
          if (active) setLoadError(e instanceof ApiError && e.status === 404
            ? 'This researcher profile is unavailable.' : 'We couldn’t load these profiles. Try again.');
        })
        .finally(() => { if (active) setLoading(false); });
    }, 0);
    return () => { active = false; window.clearTimeout(timer); };
  }, [source, directory, retry]);

  useEffect(() => {
    if (!directory) return;
    let active = true;
    api<FilterOptions>('/researcher-filter-options')
      .then(data => { if (active) { setOptions(data); setOptionsError(false); } })
      .catch(() => { if (active) setOptionsError(true); })
      .finally(() => { if (active) setOptionsLoading(false); });
    return () => { active = false; };
  }, [directory, optionsVersion]);

  async function toggle(r: Researcher) {
    setBusy({ id: r.id, action: saved ? 'remove' : 'save' });
    setError('');
    setMessage(null);
    try {
      await api(`/researchers/${r.id}/decision`, saved ? { method: 'DELETE' } : { method: 'PUT', body: JSON.stringify({ decision: 'connect' }) });
      if (saved) {
        setRows(previous => previous.filter(p => p.id !== r.id));
        setMessage({ text: `${r.name} removed from Saved.` });
      } else {
        setJustSaved(previous => [...previous, r.id]);
        setMessage({ text: `${r.name} added to Saved.`, saved: true });
      }
    } catch {
      setError(saved ? 'We couldn’t remove this collaborator. Try again.' : 'We couldn’t save this collaborator. Try again.');
    } finally {
      setBusy(null);
    }
  }

  async function discover(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (discovering || discoveryQuery.trim().length < 3) return;
    setDiscovering(true);
    setError('');
    setMessage(null);
    try {
      const result = await api<{ researchers: Researcher[] }>('/researchers/discover', {
        method: 'POST', body: JSON.stringify({ query: discoveryQuery.trim(), limit: 10 }),
      });
      setDiscoveryRows(result.researchers);
      setOptionsVersion(value => value + 1);
    } catch {
      setError('We couldn’t search ORCID. Please try again.');
    } finally {
      setDiscovering(false);
    }
  }

  async function importPublications(r: Researcher) {
    setBusy({ id: r.id, action: 'import' });
    setError('');
    setMessage(null);
    try {
      const result = await api<{ researcher: Researcher; warnings: string[] }>(`/researchers/${r.id}/import`, { method: 'POST' });
      const update = (profiles: Researcher[]) => profiles.map(row => row.id === r.id ? { ...row, ...result.researcher } : row);
      setRows(update);
      setDiscoveryRows(previous => previous && update(previous));
      setOptionsVersion(value => value + 1);
      const count = result.researcher.publicationCount;
      setMessage({ text: count > 0
        ? `${r.name}’s publications loaded.${result.warnings.length ? ' Some publication details are unavailable.' : ''}`
        : `No public publications found for ${r.name}.` });
    } catch {
      setError('We couldn’t load publications from ORCID. Try again.');
    } finally {
      setBusy(null);
    }
  }

  async function loadMore() {
    setBusy({ id: -1, action: 'more' });
    setError('');
    try {
      const data = await api<Researcher[]>(directoryPath + '&offset=' + rows.length);
      setRows(previous => [...previous, ...data]);
      setHasMore(data.length === pageSize);
    } catch {
      setError('We couldn’t load more researchers. Try again.');
    } finally {
      setBusy(null);
    }
  }

  const visible = discoveryRows ?? (saved && name ? rows.filter(r => r.name === name) : rows);
  const isLoading = discoveryRows === null && loading;
  const resultError = discoveryRows === null ? loadError : '';
  const saving = (r: Researcher) => busy?.id === r.id && busy.action === (saved ? 'remove' : 'save');

  return <><Header /><main className="directory academic-page researcher-directory">
    {id && <Link className="ui-link" to={back.to}><span aria-hidden="true">←</span> {back.label}</Link>}
    <div className="directory-heading">
      <h1>{id ? visible[0]?.name || 'Researcher' : saved ? 'Saved collaborators' : 'Researchers'}</h1>
      {!id && <p>{saved ? 'Keep track of researchers you’d like to work with.' : 'Find researchers by name, field, or institution.'}</p>}
    </div>

    {saved && <Link className="ui-link" to="/history">View recommendation history <span aria-hidden="true">→</span></Link>}

    {directory && <form className="orcid-search" onSubmit={discover}>
      <div>
        <h2>Search ORCID</h2>
        <p>Find public researcher profiles by topic or name.</p>
      </div>
      <label htmlFor="orcid-search">Topic or name</label>
      <input id="orcid-search" list="orcid-topics" placeholder="e.g. Machine learning" value={discoveryQuery}
        minLength={3} maxLength={200} onChange={e => setDiscoveryQuery(e.target.value)} required />
      <datalist id="orcid-topics">{options.research_area.map(topic => <option key={topic} value={topic} />)}</datalist>
      <button className="ui-button ui-primary" disabled={discovering || busy !== null || discoveryQuery.trim().length < 3}>
        {discovering ? 'Searching…' : 'Search ORCID'}
      </button>
    </form>}

    {!id && discoveryRows === null && (directory || rows.length > 0) && (
      <div className="directory-filters">
        {(directory ? filterKeys : ['name'] as const).map(key => (
          <label key={key}>{filterLabels[key]}
            <select value={filters[key]} disabled={busy !== null || discovering || (directory && (optionsLoading || optionsError))}
              onChange={e => { setFilters(previous => ({ ...previous, [key]: e.target.value })); setError(''); setMessage(null); }}>
              <option value="">All {key === 'name' ? 'researchers' : key === 'expertise' ? 'specialties' : filterLabels[key].toLowerCase() + 's'}</option>
              {(saved ? [...new Set(rows.map(r => r.name))].sort() : options[key]).map(value => <option key={value} value={value}>{value}</option>)}
            </select>
          </label>
        ))}
        {Object.values(filters).some(Boolean) && <button className="ui-button" disabled={busy !== null || discovering}
          onClick={() => { setFilters(emptyFilters); setError(''); setMessage(null); }}>Clear filters</button>}
      </div>
    )}
    {directory && optionsError && discoveryRows === null && (
      <div role="status" className="notice">Filters are temporarily unavailable. <button className="ui-text-button" onClick={() => setOptionsVersion(value => value + 1)}>Reload filters</button></div>
    )}
    {directory && discoveryRows !== null && (
      <div className="directory-results-bar">
        <h2>ORCID results <span>({discoveryRows.length})</span></h2>
        <button className="ui-button" disabled={discovering || busy !== null}
          onClick={() => { setDiscoveryRows(null); setError(''); setMessage(null); setRetry(value => value + 1); }}>Back to directory</button>
      </div>
    )}

    {message && <p role="status" className="notice">{message.text} {message.saved && <Link className="ui-link" to="/connections">View saved</Link>}</p>}
    {error && <p role="alert" className="form-error">{error}</p>}
    {resultError ? <div className="directory-empty" role="alert">
      <p>{resultError}</p><button className="ui-button" onClick={() => setRetry(value => value + 1)}>Try again</button>
    </div> : isLoading ? <p role="status">Loading researchers…</p> : visible.length === 0 ? (
      <div className="directory-empty">
        <p>{discoveryRows ? 'No ORCID profiles found. Try another topic or name.' : saved && !name
          ? 'Your saved collaborators will appear here.' : !Object.values(filters).some(Boolean)
            ? 'No researchers yet. Try searching ORCID.' : 'No researchers match these filters.'}</p>
        {saved && !name && <Link className="ui-button ui-primary" to="/researchers">Browse researchers</Link>}
      </div>
    ) : visible.map(r => {
      const affiliation = [...new Set([r.department, r.institution].filter(value => value && !/^affiliation (not imported|unknown)$/i.test(value)))].join(' · ');
      const areas = [...new Set([...r.areas, ...r.expertiseTags.map(tag => tag.tag)])];
      const publications = id ? r.publications : r.publications.slice(0, 2);
      const profilePath = `/researchers/${r.id}`;
      const profileState = { from: saved ? 'saved' : 'directory' };
      return <article className="researcher-card directory-card" key={r.id}>
        <div className="directory-card-header">
          <div className="directory-avatar" aria-hidden="true">{r.initials}</div>
          <div className="directory-identity">
            {!id && <h2><Link className="ui-link name-link" to={profilePath} state={profileState}>{r.name}</Link></h2>}
            {affiliation && <p className="muted">{affiliation}</p>}
            {r.canImportPublications && <span className="badge">ORCID profile</span>}
          </div>
        </div>
        {!r.canImportPublications && r.bio && <p className="directory-bio">{r.bio}</p>}
        {areas.length > 0 && <div className="researcher-tags">{areas.map(area => <span key={area}>{area}</span>)}</div>}
        {id && r.complementaryExpertise && <p className="directory-bio">{r.complementaryExpertise}</p>}
        {(r.publicationCount > 0 || id || r.canImportPublications) && <section className="directory-publications">
          <div className="directory-publications-header">
            <h3>{r.publicationCount > 0 ? `${r.publicationCount} ${r.publicationCount === 1 ? 'publication' : 'publications'}` : 'Publications'}</h3>
            {r.canImportPublications && (!r.publicationCount || id) && <button className="ui-button" disabled={busy !== null || discovering} onClick={() => void importPublications(r)}>
              {busy?.id === r.id && busy.action === 'import' ? 'Loading…' : r.publicationCount ? 'Refresh publications' : 'Load publications'}
            </button>}
          </div>
          {id && !r.canImportPublications && publications.length === 0 && <p className="muted">No publications listed.</p>}
          {publications.map((p, index) => <div className="publication-detail" key={`${p.title}-${index}`}>
            <strong>{id && p.url && /^https?:\/\//i.test(p.url)
              ? <a className="ui-link" href={p.url} target="_blank" rel="noreferrer">{p.title} <span aria-hidden="true">↗</span></a> : p.title}</strong>
            {(p.year || p.journal || p.source) && <p className="muted">{[p.year, p.journal, p.source].filter(Boolean).join(' · ')}</p>}
            {id && p.abstract && <details><summary>Read abstract</summary><p>{p.abstract}</p></details>}
          </div>)}
        </section>}
        {id && <div className="contact-links">
          {r.contactEmail && <a className="ui-link" href={`mailto:${encodeURIComponent(r.contactEmail).replace('%40', '@')}`}>Email {r.contactEmail}</a>}
          {r.identities?.map(identity => {
            const { provider, externalId } = identity;
            if (provider === 'orcid' && /^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$/i.test(externalId)) {
              return <a className="ui-link" href={`https://orcid.org/${externalId}`} target="_blank" rel="noreferrer" key={provider}>ORCID profile <span aria-hidden="true">↗</span></a>;
            }
            if (provider === 'scopus' && /^\d{6,12}$/.test(externalId)) {
              return <a className="ui-link" href={`https://www.scopus.com/authid/detail.uri?authorId=${externalId}`} target="_blank" rel="noreferrer" key={provider}>Scopus author profile <span aria-hidden="true">↗</span></a>;
            }
            return null;
          })}
        </div>}
        <div className="directory-card-actions">
          {!id && <Link className="ui-button" to={profilePath} state={profileState}>View profile <span aria-hidden="true">→</span></Link>}
          {!r.isOwnProfile && (!saved && (justSaved.includes(r.id) || r.saved)
            ? <Link className="ui-button" to="/connections">Saved <span aria-hidden="true">✓</span></Link>
            : <button className={saved ? 'ui-button ui-danger' : 'ui-button ui-primary'} disabled={busy !== null || discovering} onClick={() => void toggle(r)}>
              {saving(r) ? (saved ? 'Removing…' : 'Saving…') : saved ? 'Remove from saved' : 'Save collaborator'}
            </button>)}
          {id && r.canRequestCollaboration && <CollaborationForm researcherId={r.id} existingStatus={r.collaborationStatus} />}
          {id && !r.isOwnProfile && !r.collaborationStatus && (
            <p className="collaboration-help muted">
              {r.canRequestCollaboration
                ? 'You can send a collaboration request without saving this researcher or sharing your email.'
                : 'In-app collaboration requests are available for researchers with a platform account.'}
            </p>
          )}
        </div>
        {id && <ResearchNetwork id={r.id} name={r.name} />}
      </article>;
    })}
    {directory && discoveryRows === null && !resultError && hasMore && <button className="ui-button" disabled={busy !== null || loading || discovering}
      onClick={() => void loadMore()}>{busy?.action === 'more' ? 'Loading…' : 'Load more researchers'}</button>}
  </main></>;
}
