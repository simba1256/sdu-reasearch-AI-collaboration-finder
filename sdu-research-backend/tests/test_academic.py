import time
from datetime import timedelta
import hashlib
import httpx
import pytest
from sqlalchemy import select
from test_api import client, signup  # shared in-memory API fixture
from app.core.config import get_settings
from app.models import Researcher, AcademicIdentity, OAuthState
from app.models.entities import utc_now
from app.services.providers import ProviderClient, ProviderError, validate_id
from app.services.academic import merge_publications
from app.services.nlp import analyze, concepts
from app.services.matching import match

ORCID = '0000-0002-1825-0097'
SCOPUS = '57123456789'


@pytest.fixture
def provider(monkeypatch):
    state = {'works_status': 200, 'abstract_status': 200, 'calls': [], 'empty': False}
    def handle(request):
        state['calls'].append(request)
        path = request.url.path
        if path == '/oauth/token':
            return httpx.Response(200, json={'orcid': ORCID, 'access_token': 'test-access-token'})
        if path.endswith('/person'):
            return httpx.Response(200, json={'name': {'given-names': {'value': 'Alice'}, 'family-name': {'value': 'Researcher'}}})
        if path.endswith('/works'):
            if state['works_status'] != 200:
                return httpx.Response(state['works_status'], json={})
            groups = [] if state['empty'] else [{'work-summary': [{'put-code': 123, 'display-index': '1', 'title': {'title': {'value': 'NLP for healthcare'}}}]}]
            return httpx.Response(200, json={'group': groups})
        if '/work/' in path:
            return httpx.Response(200, json={'put-code': 123, 'title': {'title': {'value': 'NLP for healthcare'}}, 'short-description': '<p>Clinical text classification using language models.</p>', 'publication-date': {'year': {'value': '2025'}}, 'external-ids': {'external-id': [{'external-id-type': 'doi', 'external-id-value': 'https://doi.org/10.1000/TEST', 'external-id-relationship': 'self'}]}})
        if '/content/author/' in path:
            assert request.headers.get('X-ELS-APIKey') == 'test-key'
            return httpx.Response(200, json={'author-retrieval-response': [{'author-profile': {'preferred-name': {'indexed-name': 'Researcher A.'}}}]})
        if path == '/content/search/scopus':
            return httpx.Response(200, json={'search-results': {'opensearch:totalResults': '1', 'entry': [{'dc:title': 'NLP for healthcare', 'prism:doi': '10.1000/test', 'prism:coverDate': '2025-01-01', 'eid': '2-s2.0-12345'}]}})
        if '/content/abstract/' in path:
            if state['abstract_status'] != 200:
                return httpx.Response(state['abstract_status'], json={})
            return httpx.Response(200, json={'abstracts-retrieval-response': {'coredata': {'dc:description': 'Clinical text classification using language models and statistical evaluation.'}}})
        raise AssertionError(f'Unexpected provider request: {request.method} {request.url}')
    def initialize(self, settings):
        self.settings = settings
        self.started = time.monotonic()
        self.http = httpx.Client(transport=httpx.MockTransport(handle))
    monkeypatch.setattr(ProviderClient, '__init__', initialize)
    monkeypatch.setattr(get_settings(), 'scopus_api_key', 'test-key')
    return state


def link(c, headers, provider='orcid', **kwargs):
    return c.put(f'/api/v1/academic/identities/{provider}', headers=headers,
                 json={'external_id': ORCID if provider == 'orcid' else SCOPUS, **kwargs})


def test_id_validation():
    assert validate_id('orcid', f'https://orcid.org/{ORCID}') == ORCID
    assert validate_id('scopus', SCOPUS) == SCOPUS
    for bad in ['0000-0002-1825-0098', 'not-an-orcid', '../../admin', '0000000218250097']:
        with pytest.raises(ValueError):
            validate_id('orcid', bad)
    with pytest.raises(ValueError):
        validate_id('scopus', '123456 OR AU-ID(1)')


def test_nlp_keywords_tags_and_empty():
    result = analyze([{'title': 'NLP for healthcare', 'abstract': '<p>Text classification for patient diagnosis.</p>'}])
    assert {'Natural Language Processing', 'Healthcare'} <= {x['tag'] for x in result['expertiseTags']}
    assert result['keywords']
    assert result['abstractCount'] == 1
    assert analyze([])['keywords'] == []
    assert analyze([{'title': 'Genomics', 'abstract': ''}])['expertiseTags'][0]['tag'] == 'Bioinformatics'
    assert 'Healthcare' in concepts('Диагностика и медицина')
    assert 'Machine Learning' in concepts('машинное обучение')
    assert 'Machine Learning' not in concepts('chair stair mailing')


def row(id, areas, text=''):
    return Researcher(id=id, name=f'Person {id}', department='Research', areas=areas, publications=[], expertise=text, bio='', is_demo=True)


def test_semantic_alias_and_complementary_ranking():
    rows = [row(1, ['Machine Learning']), row(2, ['Healthcare'], 'clinical diagnosis'), row(3, ['Astrophysics']), row(4, ['Natural Language Processing'])]
    assert match(rows, 'анализ текста')[0]['id'] == 4
    assert match(rows, 'artificial intelligence')[0]['id'] == 1
    ranked = match(rows, 'machine learning for medical diagnosis', 'complementary', 'Machine Learning')
    assert ranked[0]['id'] == 2
    assert ranked[0]['complementaryTopics'] == ['Healthcare']
    assert ranked[-1]['match'] == 0
    assert all(0 <= r['match'] <= 100 for r in ranked)
    assert all(r['match'] == 0 for r in match(rows, 'healthcare', 'complementary'))
    assert all(r['match'] == 0 for r in match(rows, 'zxqvbnm'))


def test_embedding_path_uses_scores(monkeypatch):
    import numpy as np
    from app.services import nlp
    class FakeEncoder:
        def encode(self, texts, normalize_embeddings):
            assert normalize_embeddings
            return np.array([[1., 0.], [1., 0.], [0., 1.]])
    monkeypatch.setattr(nlp, 'embedding_model', lambda name: FakeEncoder())
    ranked = match([row(1, ['Language']), row(2, ['Physics'])], 'semantic paraphrase', backend='sentence-transformers', model_name='fixture')
    assert ranked[0]['scoreBreakdown']['embedding'] == 100
    assert ranked[0]['scoringMethod'] == 'multilingual-embeddings-hybrid-v1'


def test_merge_cross_provider_and_updated_abstract():
    old = {'title': 'A paper', 'year': '2025', 'doi': 'https://doi.org/10.1/ABC', 'abstract': 'Known abstract', 'provenance': [{'provider': 'orcid', 'externalId': ORCID, 'sourceId': '1'}]}
    new = {'title': 'A paper', 'year': '2025', 'doi': '10.1/abc', 'abstract': '', 'provenance': [{'provider': 'scopus', 'externalId': SCOPUS, 'sourceId': '2'}]}
    result = merge_publications([old], [new, new])
    assert len(result) == 1
    assert result[0]['abstract'] == 'Known abstract'
    assert len(result[0]['provenance']) == 2
    assert merge_publications(result, [new]) == result


def test_profile_authorization_and_validation(client):
    assert client.get('/api/v1/users/me/profile').status_code == 401
    h = signup(client)
    assert client.get('/api/v1/users/me/profile', headers=h).json()['publications'] == []
    r = client.put('/api/v1/users/me/profile', headers=h, json={'name': 'Alice Researcher', 'areas': ['Machine Learning', ' Machine Learning '], 'expertise': 'ML'})
    assert r.status_code == 200, r.text
    assert r.json()['areas'] == ['Machine Learning']
    assert not r.json()['isDemo']
    h2 = signup(client, 'bob@sdu.edu.kz')
    assert client.get('/api/v1/users/me/profile', headers=h2).json()['id'] is None
    assert client.put('/api/v1/users/me/profile', headers=h, json={'name': '  '}).status_code == 422
    assert client.get('/api/v1/matches?query=%20%20%20', headers=h).status_code == 422
    assert client.get('/api/v1/matches?query=machine%20learning', headers=h).json() == []  # own profile excluded


def test_link_import_repeat_and_unlink(client, provider):
    h = signup(client)
    first = link(client, h)
    assert first.status_code == 200, first.text
    assert first.json()['import']['status'] == 'completed'
    assert first.json()['identity']['ownershipVerified'] is False
    assert first.json()['identity']['recordFound'] is True
    assert link(client, h).json()['import']['status'] == 'completed'
    p = client.get('/api/v1/users/me/profile', headers=h).json()
    assert len(p['publications']) == 1
    assert p['publications'][0]['doi'] == '10.1000/test'
    assert p['expertiseTags'] and p['keywords']
    assert link(client, h, 'scopus').status_code == 200
    p = client.get('/api/v1/users/me/profile', headers=h).json()
    assert len(p['publications']) == 1
    assert len(p['publications'][0]['provenance']) == 2
    assert client.delete('/api/v1/academic/identities/orcid', headers=h).status_code == 200
    p = client.get('/api/v1/users/me/profile', headers=h).json()
    assert len(p['publications']) == 1  # still in Scopus
    assert len(p['publications'][0]['provenance']) == 1
    assert client.delete('/api/v1/academic/identities/scopus', headers=h).status_code == 200
    p = client.get('/api/v1/users/me/profile', headers=h).json()
    assert p['publications'] == [] and p['expertiseTags'] == []


def test_import_failure_preserves_data_and_isolation(client, provider):
    h = signup(client)
    link(client, h)
    provider['works_status'] = 429
    r = client.post('/api/v1/academic/import/orcid', headers=h)
    assert r.json()['status'] == 'failed'
    assert 'rate limit' in r.json()['error']
    p = client.get('/api/v1/users/me/profile', headers=h).json()
    assert len(p['publications']) == 1
    assert p['importHistory'][0]['status'] == 'failed'
    other = signup(client, 'bob@sdu.edu.kz')
    assert client.post('/api/v1/academic/import/orcid', headers=other).status_code == 409
    assert client.get('/api/v1/users/me/profile', headers=other).json()['importHistory'] == []


def test_missing_abstract_and_empty_works(client, provider):
    h = signup(client)
    provider['abstract_status'] = 403
    r = link(client, h, 'scopus')
    assert r.json()['import']['status'] == 'partial'
    assert client.get('/api/v1/users/me/profile', headers=h).json()['expertiseTags']
    provider['empty'] = True
    r = link(client, h)
    assert r.json()['import']['status'] == 'completed'
    assert r.json()['import']['importedCount'] == 0


def test_credentials_and_bad_ids(client, monkeypatch):
    h = signup(client)
    monkeypatch.setattr(get_settings(), 'scopus_api_key', '')
    monkeypatch.setattr(get_settings(), 'orcid_client_id', '')
    assert link(client, h, 'scopus').status_code == 503
    assert link(client, h, external_id='0000-0002-1825-0098').status_code == 422
    assert client.post('/api/v1/academic/orcid/authorize', headers=h).status_code == 503
    status = client.get('/api/v1/academic/status', headers=h).json()
    assert status['scopusConfigured'] is False
    assert 'scopus_api_key' not in status


def test_oauth_single_use_state_and_ownership(client, provider, monkeypatch):
    from urllib.parse import urlparse, parse_qs
    monkeypatch.setattr(get_settings(), 'orcid_client_id', 'APP-test')
    monkeypatch.setattr(get_settings(), 'orcid_client_secret', 'secret')
    h = signup(client)
    url = client.post('/api/v1/academic/orcid/authorize', headers=h).json()['url']
    state = parse_qs(urlparse(url).query)['state'][0]
    callback = f'/api/v1/academic/orcid/callback?state={state}&code=test-code'
    r = client.get(callback, follow_redirects=False)
    assert r.status_code == 303, r.text
    assert 'orcid=linked' in r.headers['location']
    p = client.get('/api/v1/users/me/profile', headers=h).json()
    assert p['identities'][0]['ownershipVerified'] is True
    assert client.get(callback, follow_redirects=False).status_code == 400
    assert client.get('/api/v1/academic/orcid/callback?state=' + 'x'*40 + '&code=evil', follow_redirects=False).status_code == 400


def test_oauth_cancellation(client, provider, monkeypatch):
    from urllib.parse import urlparse, parse_qs
    monkeypatch.setattr(get_settings(), 'orcid_client_id', 'APP-test')
    monkeypatch.setattr(get_settings(), 'orcid_client_secret', 'secret')
    h = signup(client)
    url = client.post('/api/v1/academic/orcid/authorize', headers=h).json()['url']
    state = parse_qs(urlparse(url).query)['state'][0]
    r = client.get(f'/api/v1/academic/orcid/callback?state={state}&error=access_denied', follow_redirects=False)
    assert r.status_code == 303
    assert 'cancelled' in r.headers['location']
    assert client.get('/api/v1/users/me/profile', headers=h).json()['identities'] == []


def test_saved_decisions_and_nlp_endpoint(client):
    a, b = signup(client), signup(client, 'bob@sdu.edu.kz')
    p = client.put('/api/v1/users/me/profile', headers=a, json={'name': 'Alice', 'areas': ['NLP']}).json()
    rid = p['id']
    for _ in range(2):
        assert client.put(f'/api/v1/researchers/{rid}/decision', headers=b, json={'decision': 'connect'}).status_code == 200
    assert len(client.get('/api/v1/connections', headers=b).json()) == 1
    assert client.get('/api/v1/connections', headers=a).json() == []
    assert client.delete(f'/api/v1/researchers/{rid}/decision', headers=b).status_code == 200
    assert client.get('/api/v1/connections', headers=b).json() == []
    result = client.post('/api/v1/nlp/analyze', headers=a, json={'text': 'машинное обучение в медицине'}).json()
    assert {'Machine Learning', 'Healthcare'} <= {t['tag'] for t in result['expertiseTags']}


def test_scopus_pagination_and_limits(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, 'scopus_api_key', 'test-key')
    monkeypatch.setattr(s, 'import_max_publications', 26)
    starts = []
    def handle(request):
        start = int(request.url.params['start'])
        count = int(request.url.params['count'])
        starts.append(start)
        return httpx.Response(200, json={'search-results': {'opensearch:totalResults': '30', 'entry': [{'dc:title': f'Publication {i}', 'prism:coverDate': '2025-01-01'} for i in range(start, min(start+count, 30))]}})
    with ProviderClient(s) as connection:
        connection.http.close()
        connection.http = httpx.Client(transport=httpx.MockTransport(handle))
        result = connection.scopus_publications(SCOPUS)
    assert starts == [0, 25]
    assert len(result.publications) == 26
    assert '26 of 30' in result.warnings[-1]


@pytest.mark.parametrize('status,expected', [(401, 503), (403, 503), (404, 404), (429, 429), (500, 502)])
def test_provider_http_failures(status, expected):
    with ProviderClient(get_settings()) as connection:
        connection.http.close()
        connection.http = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(status, json={})))
        with pytest.raises(ProviderError) as error:
            connection.request('GET', 'https://pub.orcid.org/v3.0/example/works')
        assert error.value.status == expected


def test_invalid_json_and_time_budget():
    with ProviderClient(get_settings()) as connection:
        connection.http.close()
        connection.http = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, text='not JSON')))
        with pytest.raises(ProviderError, match='invalid JSON'):
            connection.request('GET', 'https://pub.orcid.org/v3.0/example/works')
        connection.started = time.monotonic() - 80
        with pytest.raises(ProviderError, match='time budget'):
            connection.request('GET', 'https://pub.orcid.org/v3.0/example/works')


def test_expired_oauth_and_duplicate_verified_identity(client, provider, monkeypatch):
    from contextlib import contextmanager
    from urllib.parse import urlparse, parse_qs
    from app.main import app
    from app.db.session import get_db
    h = signup(client)
    user_id = client.get('/api/v1/users/me', headers=h).json()['id']
    state = 'expired-state-' + 'z'*30
    with contextmanager(app.dependency_overrides[get_db])() as db:
        db.add(OAuthState(state_hash=hashlib.sha256(state.encode()).hexdigest(), user_id=user_id, expires_at=utc_now() - timedelta(seconds=1)))
        db.commit()
    assert client.get(f'/api/v1/academic/orcid/callback?state={state}&code=x').status_code == 400
    monkeypatch.setattr(get_settings(), 'orcid_client_id', 'APP-test')
    monkeypatch.setattr(get_settings(), 'orcid_client_secret', 'secret')
    for headers, expected in [(h, 303), (signup(client, 'other@sdu.edu.kz'), 409)]:
        url = client.post('/api/v1/academic/orcid/authorize', headers=headers).json()['url']
        token = parse_qs(urlparse(url).query)['state'][0]
        result = client.get(f'/api/v1/academic/orcid/callback?state={token}&code=x', follow_redirects=False)
        assert result.status_code == expected


def test_seed_diversity_and_evidence(monkeypatch):
    from sqlalchemy import create_engine, func
    from sqlalchemy.orm import Session
    from app.db.session import Base
    import demo_fixture as seed
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    monkeypatch.setattr(seed, 'SessionLocal', lambda: Session(engine))
    seed.main()
    with Session(engine) as db:
        rows = list(db.scalars(select(Researcher)))
        assert len(rows) == len({r.demo_key for r in rows}) == 100
        assert sum(len(r.publications) for r in rows) == 300
        assert all(r.is_demo and r.keywords and r.expertise_tags for r in rows)
        assert len({r.department for r in rows}) >= 8
        assert match(rows, 'climate satellite observations')[0]['match'] > 0
        assert match(rows, 'геномика')[0]['id'] != match(rows, 'astrophysics')[0]['id']
