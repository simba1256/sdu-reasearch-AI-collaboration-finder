"""Public ORCID v3 and Elsevier Scopus connectors. No credentials in responses."""
import re
import time
from dataclasses import dataclass, field
from functools import lru_cache
from urllib.parse import urlparse
import httpx
from app.services.nlp import clean


class ProviderError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


@dataclass
class PublicationBatch:
    publications: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def validate_id(provider, value):
    value = value.strip()
    if provider == 'orcid':
        value = re.sub(r'^https?://(?:sandbox\.)?orcid\.org/', '', value).rstrip('/').upper()
        if not re.fullmatch(r'\d{4}-\d{4}-\d{4}-\d{3}[\dX]', value):
            raise ValueError('ORCID must have the form 0000-0000-0000-000X')
        digits = value.replace('-', '')
        total = 0
        for digit in digits[:-1]:
            total = (total + int(digit)) * 2
        check = (12 - total % 11) % 11
        if digits[-1] != ('X' if check == 10 else str(check)):
            raise ValueError('Invalid ORCID checksum')
    elif provider == 'scopus':
        if not re.fullmatch(r'\d{6,12}', value):
            raise ValueError('Scopus Author ID must contain 6–12 digits')
    else:
        raise ValueError('Unknown provider')
    return value


def safe_url(value):
    value = str(value or '').strip()
    return value if urlparse(value).scheme in {'https', 'http'} else None


def doi_value(value):
    return re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', str(value or '').strip(), flags=re.I).lower()


def value(data, *path):
    for key in path:
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


def as_list(data):
    return data if isinstance(data, list) else [data] if isinstance(data, dict) else []


class ProviderClient:
    def __init__(self, settings):
        self.settings = settings
        self.http = httpx.Client(timeout=settings.provider_timeout_seconds, follow_redirects=False)
        self.started = time.monotonic()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.http.close()

    def request(self, method, url, **kwargs):
        if time.monotonic() - self.started > 75:
            raise ProviderError('Import time budget reached. Retry to refresh remaining metadata.', 504)
        try:
            r = self.http.request(method, url, **kwargs)
        except httpx.TimeoutException as exc:
            raise ProviderError('Academic provider timed out. Please retry.', 504) from exc
        except httpx.HTTPError as exc:
            raise ProviderError('Academic provider is unreachable. Please retry.') from exc
        if r.status_code in (401, 403):
            raise ProviderError('Provider denied access. Check server API credentials and institutional permissions.', 503)
        if r.status_code == 404:
            raise ProviderError('Academic record was not found or is not public.', 404)
        if r.status_code == 429:
            raise ProviderError('Provider rate limit reached. Please retry later.', 429)
        if not r.is_success:
            raise ProviderError(f'Academic provider returned HTTP {r.status_code}.')
        try:
            data = r.json()
        except ValueError as exc:
            raise ProviderError('Academic provider returned invalid JSON.') from exc
        if not isinstance(data, dict) or data.get('error') or data.get('service-error'):
            raise ProviderError('Academic provider returned an error response.')
        return data

    @property
    def orcid_host(self):
        return 'https://sandbox.orcid.org' if self.settings.orcid_sandbox else 'https://orcid.org'

    @property
    def orcid_api(self):
        return 'https://pub.sandbox.orcid.org/v3.0' if self.settings.orcid_sandbox else 'https://pub.orcid.org/v3.0'

    def orcid_headers(self, token=None):
        token = token or self.settings.orcid_public_token
        if not token and self.settings.orcid_client_id and self.settings.orcid_client_secret:
            token = public_token(self.orcid_host, self.settings.orcid_client_id, self.settings.orcid_client_secret)
        return {'Accept': 'application/json', **({'Authorization': f'Bearer {token}'} if token else {})}

    def orcid_person(self, external_id, token=None):
        data = self.request('GET', f'{self.orcid_api}/{external_id}/person', headers=self.orcid_headers(token))
        if not isinstance(data.get('name'), dict):
            raise ProviderError('ORCID record has no accessible public person information.', 404)
        name = data['name']
        return clean(' '.join(str(value(name, p, 'value') or '') for p in ['given-names', 'family-name']))

    def orcid_publications(self, external_id, token=None):
        headers = self.orcid_headers(token)
        data = self.request('GET', f'{self.orcid_api}/{external_id}/works', headers=headers)
        if 'group' not in data:
            raise ProviderError('ORCID works response has an unexpected format.')
        result = PublicationBatch()
        groups = data.get('group') or []
        limit = min(500, max(1, self.settings.import_max_publications))
        if len(groups) > limit:
            result.warnings.append(f'Import limited to {limit} of {len(groups)} ORCID work groups. Increase IMPORT_MAX_PUBLICATIONS to import more.')
        for group in groups[:limit]:
            summaries = group.get('work-summary') or []
            if not summaries:
                continue
            summary = max(summaries, key=lambda s: int(s.get('display-index') or 0))
            code = str(summary.get('put-code', ''))
            if not code.isdigit():
                result.warnings.append('Skipped work without a valid put-code.')
                continue
            work = summary
            try:
                work = self.request('GET', f'{self.orcid_api}/{external_id}/work/{code}', headers=headers)
            except ProviderError as exc:
                result.warnings.append(f'Work {code}: {exc} Using summary metadata.')
            title = clean(value(work, 'title', 'title', 'value'))
            if not title:
                continue
            ids = value(work, 'external-ids', 'external-id') or []
            doi = next((doi_value(x.get('external-id-value')) for x in ids if x.get('external-id-type', '').lower() == 'doi' and x.get('external-id-relationship', 'self') == 'self'), '')
            year = value(work, 'publication-date', 'year', 'value')
            result.publications.append({'title': title, 'abstract': clean(work.get('short-description')), 'doi': doi or None, 'year': str(year) if year else None,
                'journal': clean(value(work, 'journal-title', 'value')), 'url': safe_url(value(work, 'url', 'value')) or (f'https://doi.org/{doi}' if doi else None),
                'source': 'ORCID', 'provenance': [{'provider': 'orcid', 'externalId': external_id, 'sourceId': code}]})
        return result

    def scopus_headers(self):
        if not self.settings.scopus_api_key:
            raise ProviderError('SCOPUS_API_KEY is not configured on the server.', 503)
        return {'Accept': 'application/json', 'X-ELS-APIKey': self.settings.scopus_api_key,
                **({'X-ELS-Insttoken': self.settings.scopus_insttoken} if self.settings.scopus_insttoken else {})}

    def scopus_person(self, external_id):
        data = self.request('GET', f'https://api.elsevier.com/content/author/author_id/{external_id}', headers=self.scopus_headers())
        profiles = as_list(data.get('author-retrieval-response'))
        if not profiles or profiles[0].get('error-response'):
            raise ProviderError('Scopus author record not found or access denied.', 404)
        person = value(profiles[0], 'author-profile', 'preferred-name') or {}
        return clean(person.get('indexed-name') or ' '.join([person.get('given-name', ''), person.get('surname', '')]))

    def scopus_publications(self, external_id):
        headers = self.scopus_headers()
        result = PublicationBatch()
        limit = min(500, max(1, self.settings.import_max_publications))
        start, total, enrich = 0, 1, True
        while start < total and start < limit:
            try:
                data = self.request('GET', 'https://api.elsevier.com/content/search/scopus', headers=headers,
                    params={'query': f'AU-ID({external_id})', 'start': start, 'count': min(25, limit-start), 'view': 'STANDARD'})
            except ProviderError as exc:
                if not result.publications:
                    raise
                result.warnings.append(str(exc)); break
            search = data.get('search-results')
            if not isinstance(search, dict) or 'opensearch:totalResults' not in search:
                raise ProviderError('Unexpected Scopus search response.')
            total = int(search['opensearch:totalResults'])
            entries = as_list(search.get('entry'))
            if total == 0:
                break
            if not entries or any('error' in e for e in entries):
                raise ProviderError('Scopus returned incomplete search results.')
            for entry in entries:
                title = clean(entry.get('dc:title'))
                if not title:
                    continue
                eid = str(entry.get('eid') or '')
                abstract = clean(entry.get('dc:description'))
                if enrich and re.fullmatch(r'2-s2\.0-\d+', eid):
                    try:
                        detail = self.request('GET', f'https://api.elsevier.com/content/abstract/eid/{eid}', headers=headers, params={'view': 'FULL'})
                        abstract = clean(value(detail, 'abstracts-retrieval-response', 'coredata', 'dc:description'))
                    except ProviderError as exc:
                        result.warnings.append(f'Abstract enrichment unavailable: {exc} Titles will still be analyzed.')
                        enrich = False
                doi = doi_value(entry.get('prism:doi'))
                links = as_list(entry.get('link'))
                result.publications.append({'title': title, 'abstract': abstract, 'doi': doi or None, 'year': str(entry.get('prism:coverDate', ''))[:4] or None,
                    'journal': clean(entry.get('prism:publicationName')), 'url': next((safe_url(x.get('@href')) for x in links if x.get('@ref') == 'scopus'), None) or (f'https://doi.org/{doi}' if doi else None),
                    'source': 'Scopus', 'provenance': [{'provider': 'scopus', 'externalId': external_id, 'sourceId': eid or str(entry.get('dc:identifier', ''))}]})
            start += len(entries)
        if total > limit:
            result.warnings.append(f'Import limited to {limit} of {total} Scopus publications. Increase IMPORT_MAX_PUBLICATIONS to import more.')
        return result

    def exchange_code(self, code):
        s = self.settings
        return self.request('POST', self.orcid_host + '/oauth/token', headers={'Accept': 'application/json'}, data={
            'client_id': s.orcid_client_id, 'client_secret': s.orcid_client_secret, 'grant_type': 'authorization_code', 'code': code, 'redirect_uri': s.orcid_redirect_uri})


@lru_cache(maxsize=4)
def public_token(host, client_id, client_secret):
    from app.core.config import get_settings
    with ProviderClient(get_settings()) as client:
        data = client.request('POST', host + '/oauth/token', headers={'Accept': 'application/json'}, data={
            'client_id': client_id, 'client_secret': client_secret, 'grant_type': 'client_credentials', 'scope': '/read-public'})
        if not data.get('access_token'):
            raise ProviderError('ORCID did not return a public access token.', 503)
        return data['access_token']
