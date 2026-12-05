import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router';
import Header from '../components/Header';
import { api, errorMessage, type AcademicProfile, type AcademicStatus, type ImportRun } from '../api/client';

export default function ProfilePage({ publicationsOnly = false }: { publicationsOnly?: boolean }) {
  const [profile, setProfile] = useState<AcademicProfile | null>(null);
  const [status, setStatus] = useState<AcademicStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [orcid, setOrcid] = useState('');
  const [scopus, setScopus] = useState('');
  const [params] = useSearchParams();
  const { hash } = useLocation();
  const contactEmail = useRef<HTMLInputElement>(null);
  const [form, setForm] = useState({ name: '', institution: 'SDU University', department: '', bio: '', expertise: '', areas: '', share_contact_email: false });
  function applyProfile(p: AcademicProfile) {
    setProfile(p);
    setOrcid(p.identities.find(i => i.provider === 'orcid')?.externalId || '');
    setScopus(p.identities.find(i => i.provider === 'scopus')?.externalId || '');
    setForm({ name: p.name, institution: p.institution ?? 'SDU University', department: p.department, bio: p.bio, expertise: p.complementaryExpertise, areas: p.areas.join(', '), share_contact_email: p.shareContactEmail });
  }
  useEffect(() => {
    let active = true;
    Promise.all([api<AcademicProfile>('/users/me/profile'), api<AcademicStatus>('/academic/status')])
      .then(([p, s]) => { if (active) { applyProfile(p); setStatus(s); } })
      .catch(e => { if (active) setError(errorMessage(e)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  useEffect(() => {
    if (!loading && hash === '#profile-contact-email') contactEmail.current?.focus();
  }, [hash, loading]);
  async function perform(name: string, action: () => Promise<string>) {
    if (busy) return;
    setBusy(name); setError(''); setMessage('');
    try { setMessage(await action()); applyProfile(await api<AcademicProfile>('/users/me/profile')); }
    catch (e) { setError(errorMessage(e)); }
    finally { setBusy(''); }
  }
  function importMessage(run: ImportRun) {
    if (run.status === 'failed') return 'Couldn’t import publications. Try again from Connected records.';
    const count = run.importedCount;
    return `${count} ${count === 1 ? 'publication' : 'publications'} imported.${run.warnings.length ? ' Some details are unavailable.' : ''}`;
  }
  function save(event: FormEvent) {
    event.preventDefault();
    void perform('profile', async () => {
      await api('/users/me/profile', { method: 'PUT', body: JSON.stringify({ ...form, areas: form.areas.split(',').map(s => s.trim()).filter(Boolean) }) });
      return 'Profile saved. Matching will use your updated expertise.';
    });
  }
  function link(provider: 'orcid' | 'scopus') {
    void perform(provider, async () => {
      const result = await api<{ import: ImportRun | null }>(`/academic/identities/${provider}`, { method: 'PUT', body: JSON.stringify({ external_id: provider === 'orcid' ? orcid : scopus, import_publications: true }) });
      return `Research profile linked. ${result.import ? importMessage(result.import) : ''}`;
    });
  }
  function oauth() {
    void perform('oauth', async () => {
      const result = await api<{ url: string }>('/academic/orcid/authorize', { method: 'POST' });
      window.location.assign(result.url);
      return 'Opening ORCID…';
    });
  }
  const oauthOutcome = params.get('orcid');
  const oauthMessages: Record<string, string> = {
    linked: 'ORCID connected and publications imported.',
    'linked-import-warning': 'ORCID connected. Some publication details are unavailable.',
    cancelled: 'ORCID connection cancelled.',
    failed: 'Couldn’t connect to ORCID. Please try again.',
  };
  return <><Header /><main className="directory academic-page">
    <div className="page-title-row"><div><h1>{publicationsOnly ? 'My publications' : 'My profile'}</h1></div><Link to={publicationsOnly ? '/profile' : '/publications'}>{publicationsOnly ? 'Edit profile' : 'View publications'} →</Link></div>
    {loading && <p>Loading your academic profile…</p>}
    {error && <p role="alert" className="form-error">{error}</p>}
    {message && <p role="status" className="notice">{message}</p>}
    {oauthOutcome && oauthMessages[oauthOutcome] && <p role="status" className="notice">{oauthMessages[oauthOutcome]}</p>}
    {busy && <p role="status">{busy === 'profile' ? 'Saving…' : 'Updating your academic records…'}</p>}
    {profile && <>
      {!publicationsOnly && <>
        <form className="researcher-card academic-form" onSubmit={save}>
          <Link to="/interests">Edit interests →</Link>
          <h2>Profile & expertise</h2><p>Your expertise is used to find skills that complement yours. Research topics can be entered in English or Russian.</p>
          <label>Full name<input required minLength={2} maxLength={120} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></label>
          <label>Institution<input maxLength={200} value={form.institution} onChange={e => setForm({ ...form, institution: e.target.value })} /></label>
          <label>Department<input maxLength={200} value={form.department} onChange={e => setForm({ ...form, department: e.target.value })} /></label>
          <label>Research areas, separated by commas<input maxLength={2000} placeholder="Machine Learning, Healthcare" value={form.areas} onChange={e => setForm({ ...form, areas: e.target.value })} /></label>
          <label>Your expertise<textarea maxLength={500} placeholder="What methods and domain skills can you contribute?" value={form.expertise} onChange={e => setForm({ ...form, expertise: e.target.value })} /></label>
          <label>Biography<textarea maxLength={2000} value={form.bio} onChange={e => setForm({ ...form, bio: e.target.value })} /></label>
          <label className="profile-contact-choice">
            <input id="profile-contact-email" ref={contactEmail} type="checkbox" aria-describedby="profile-contact-help" checked={form.share_contact_email}
              onChange={e => setForm({ ...form, share_contact_email: e.target.checked })} />
            <span>Show my account email to signed-in researchers</span>
          </label>
          <p id="profile-contact-help" className="muted">Optional. You can send and receive collaboration requests with your email hidden.</p>
          <button className="primary-button" disabled={Boolean(busy)}>Save profile</button>
        </form>
        <section className="researcher-card"><h2>Connect research accounts</h2>
          <p>Add publications from your ORCID or Scopus profile.</p>
          <div className="identity-grid">
            <div className="identity-panel"><h3>ORCID {status?.orcidSandbox && <span className="badge">Test mode</span>}</h3>
              <button className="primary-button" disabled={Boolean(busy) || !status?.orcidOAuthConfigured} onClick={oauth}>Connect & verify with ORCID</button>
              {!status?.orcidOAuthConfigured && <p className="muted">You can import publications by entering your ORCID iD below.</p>}
              <label htmlFor="orcid-id">Public ORCID iD</label><input id="orcid-id" placeholder="0000-0002-1825-0097" value={orcid} maxLength={100} onChange={e => setOrcid(e.target.value)} />
              <button disabled={Boolean(busy) || !orcid.trim()} onClick={() => link('orcid')}>Link ID & import publications</button>
            </div>
            <div className="identity-panel"><h3>Scopus</h3>
              <p>Find your Author ID on your Scopus profile.</p>
              <label htmlFor="scopus-id">Scopus Author ID</label><input id="scopus-id" inputMode="numeric" placeholder="11-digit Author ID" value={scopus} maxLength={12} onChange={e => setScopus(e.target.value)} />
              <button disabled={Boolean(busy) || !scopus.trim() || !status?.scopusConfigured} onClick={() => link('scopus')}>Link ID & import publications</button>
              {!status?.scopusConfigured && <p className="muted">Scopus import is currently unavailable.</p>}
            </div>
          </div>
        </section>
      </>}
      <section className="researcher-card"><h2>Connected records</h2>
        {profile.identities.length === 0 ? <p>No records linked. <Link to="/profile">Connect your academic identifiers</Link>.</p> : profile.identities.map(i => <div className="linked-record" key={i.provider}>
          <div><strong>{i.provider.toUpperCase()} · {i.externalId}</strong><p>{i.ownershipVerified ? 'Verified through ORCID' : 'Linked public profile'}</p><small>Last import: {i.lastImportAt ? new Date(i.lastImportAt).toLocaleString() : 'Not yet imported'}</small></div>
          <div className="inline-actions"><button disabled={Boolean(busy)} onClick={() => void perform(i.provider, async () => importMessage(await api<ImportRun>(`/academic/import/${i.provider}`, { method: 'POST' })))}>Refresh publications</button><button disabled={Boolean(busy)} onClick={() => void perform(i.provider, async () => { await api(`/academic/identities/${i.provider}`, { method: 'DELETE' }); return 'Profile disconnected and its publications removed. Publications from other connected profiles were kept.'; })}>Unlink</button></div>
        </div>)}
      </section>
      <section className="researcher-card"><div className="page-title-row"><h2>Topics from your publications</h2><button disabled={Boolean(busy) || !profile.publications.length} onClick={() => void perform('nlp', async () => { await api('/academic/analyze', { method: 'POST' }); return 'Research topics updated.'; })}>Refresh topics</button></div>
        {profile.expertiseTags.length ? <div className="researcher-tags">{profile.expertiseTags.map(t => <span key={t.tag}>{t.tag} · {t.publicationCount} papers</span>)}</div> : <p>Import publications to see your research topics.</p>}
        
      </section>
      <section className="researcher-card"><h2>{profile.publications.length} publications</h2>
        {profile.publications.map((p, index) => <article className="publication-detail" key={`${p.doi || p.title}-${index}`}><h3>{p.url && /^https?:\/\//.test(p.url) ? <a href={p.url} target="_blank" rel="noreferrer">{p.title} ↗</a> : p.title}</h3><p className="muted">{[p.year, p.journal, p.source].filter(Boolean).join(' · ')}</p>{p.abstract ? <details><summary>Read abstract</summary><p>{p.abstract}</p></details> : null}</article>)}
        {!profile.publications.length && <p>Your publication list will appear after importing a linked academic record.</p>}
      </section>
      <section className="researcher-card"><h2>Import history</h2>{profile.importHistory.length === 0 ? <p>No imports yet.</p> : profile.importHistory.map(run => <div className="import-run" key={run.id}><strong>{run.provider.toUpperCase()} · {run.status === "failed" ? "Failed" : `${run.importedCount} imported`}</strong><small>{new Date(run.createdAt).toLocaleString()}</small>{run.error && <p className="form-error">Couldn’t import publications.</p>}{run.warnings.length > 0 && <p>Some publication details are unavailable.</p>}</div>)}</section>
    </>}
  </main></>;
}
