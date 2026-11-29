from test_api import client, signup
from app.db.session import get_db
from app.main import app
from app.models import Researcher
from app.services.providers import ProviderClient, ProviderError
import pytest


def add_rows():
    override = app.dependency_overrides[get_db]
    with next(override()) as db:
        for i, area in enumerate(['Machine Learning', 'Machine Learning', 'Healthcare', 'Healthcare']):
            db.add(Researcher(name=f'Candidate {i}', department='CS' if i < 2 else 'Medicine',
                institution='SDU University' if i < 3 else 'Oxford', areas=[area],
                publications=[], expertise=area, bio='', is_demo=False))
        db.commit()


def test_filters_and_scope(client):
    h = signup(client); add_rows()
    for query, count in [('department=CS', 2), ('research_area=healthcare', 2), ('institution=oxford', 1),
                         ('expertise=Machine', 2), ('scope=local', 3), ('scope=external', 1),
                         ('department=Medicine&institution=Oxford&expertise=Healthcare', 1), ('q=absent', 0)]:
        response = client.get('/api/v1/researchers?' + query, headers=h)
        assert response.status_code == 200, response.text
        assert len(response.json()) == count
    r = client.put('/api/v1/users/me/profile', headers=h, json={'name': 'Alice', 'institution': 'Other University'})
    assert r.json()['institution'] == 'Other University'


@pytest.mark.parametrize('decision,sign', [('connect', 1), ('pass', -1)])
def test_session_feedback_updates_ranking_and_isolates_users(client, decision, sign):
    h = signup(client); other = signup(client, 'other@sdu.edu.kz'); add_rows()
    path = '/api/v1/matches?query=Machine%20Learning%20Healthcare'
    original = client.get(path + '&session_id=s1', headers=h).json()
    candidate = original[0]
    assert client.put(f"/api/v1/researchers/{candidate['id']}/decision", headers=h,
                      json={'decision': decision, 'session_id': 's1'}).status_code == 200
    changed = client.get(path + '&session_id=s1', headers=h).json()
    assert candidate['id'] not in [r['id'] for r in changed]
    assert any(sign * r['feedbackAdjustment'] > 0 for r in changed)
    for headers, session in [(h, 's2'), (other, 's1')]:
        rows = client.get(path + '&session_id=' + session, headers=headers).json()
        assert [r['id'] for r in rows] == [r['id'] for r in original]
        assert all(r['feedbackAdjustment'] == 0 for r in rows)
    assert all(0 <= r['match'] <= 100 for r in changed)


def test_discovery_deduplicates_and_preserves_unknown_expertise(client, monkeypatch):
    h = signup(client)
    def request(self, method, url, **kwargs):
        assert 'expanded-search' in url
        return {'expanded-result': [{'orcid-id': '0000-0002-1825-0097', 'given-names': 'Public',
                'family-names': 'Researcher', 'institution-name': ['Oxford']}]}
    monkeypatch.setattr(ProviderClient, 'request', request)
    for _ in range(2):
        response = client.post('/api/v1/researchers/discover', headers=h, json={'query': 'healthcare'})
        assert response.status_code == 200, response.text
        row = response.json()['researchers'][0]
        assert row['institution'] == 'Oxford'
        assert row['areas'] == [] and row['publications'] == []
        assert row['isDemo'] is False
    assert len(client.get('/api/v1/researchers?scope=external', headers=h).json()) == 1
    def denied(*args, **kwargs):
        raise ProviderError('Provider denied access', 503)
    monkeypatch.setattr(ProviderClient, 'request', denied)
    assert client.post('/api/v1/researchers/discover', headers=h, json={'query': 'healthcare'}).status_code == 503
    assert client.post('/api/v1/researchers/discover', headers=h, json={'query': '  '}).status_code == 422
    assert client.post('/api/v1/researchers/discover', json={'query': 'test'}).status_code == 401


def test_external_evidence_enrichment(client, monkeypatch):
    from app.services.providers import PublicationBatch
    h = signup(client)
    with next(app.dependency_overrides[get_db]()) as db:
        row = Researcher(name='External Researcher', department='', institution='Oxford',
            areas=[], publications=[], expertise='', bio='', is_demo=False,
            source_identifiers=[{'provider': 'orcid', 'externalId': '0000-0002-1825-0097'}])
        db.add(row); db.commit(); row_id = row.id
    monkeypatch.setattr(ProviderClient, 'orcid_publications', lambda *a: PublicationBatch(
        publications=[{'title': 'Machine Learning for healthcare', 'abstract': 'Clinical medical diagnosis'}]))
    response = client.post(f'/api/v1/researchers/{row_id}/import', headers=h)
    assert response.status_code == 200, response.text
    assert response.json()['researcher']['publicationCount'] == 1
    results = client.get('/api/v1/matches?query=Machine%20learning%20healthcare&scope=external', headers=h).json()
    assert results[0]['id'] == row_id and results[0]['match'] > 0
    assert client.post(f'/api/v1/researchers/{row_id}/import', headers=h).json()['researcher']['publicationCount'] == 1


def test_dropdown_options_cover_all_pages_and_exact_filtering(client):
    h = signup(client)
    with next(app.dependency_overrides[get_db]()) as db:
        for i in range(205):
            db.add(Researcher(name=f'Person {i}', department='CS', institution='SDU University',
                areas=['AI'], publications=[], expertise='Statistics', bio='', is_demo=False))
        db.add(Researcher(name='Last external', department='CS Advanced', institution='Oxford',
            areas=[], publications=[], expertise='', bio='', is_demo=False,
            expertise_tags=[{'tag': 'Healthcare', 'keywords': ['medical'], 'publicationCount': 1}]))
        db.commit()
    assert client.get('/api/v1/researcher-filter-options').status_code == 401
    choices = client.get('/api/v1/researcher-filter-options', headers=h).json()
    assert len(choices['name']) == 206
    assert choices['department'] == ['CS', 'CS Advanced']
    assert choices['institution'] == ['Oxford', 'SDU University']
    assert choices['research_area'] == ['AI', 'Healthcare']
    assert choices['expertise'] == ['Healthcare', 'Statistics']
    path = '/api/v1/researchers?exact_filters=true&'
    assert len(client.get(path + 'department=CS&limit=200', headers=h).json()) == 200
    assert len(client.get(path + 'department=CS&limit=200&offset=200', headers=h).json()) == 5
    rows = client.get(path + 'research_area=Healthcare&institution=Oxford&expertise=Healthcare', headers=h).json()
    assert [r['name'] for r in rows] == ['Last external']
    assert client.get(path + 'department=C', headers=h).json() == []
    rows = client.get(path + 'q=Person%201', headers=h).json()
    assert [r['name'] for r in rows] == ['Person 1']

