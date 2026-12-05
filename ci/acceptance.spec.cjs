const { test, expect } = require('@playwright/test');
const { randomUUID } = require('node:crypto');

const api = 'http://localhost:8000/api/v1';
const password = 'TestPassword123!';
const member = 'qa-member@sdu.edu.kz';
const idea = 'Machine learning';

async function signIn(page, email = `qa-${randomUUID()}@sdu.edu.kz`) {
  const existing = email === member || email === 'qa-admin@sdu.edu.kz';
  const response = await page.request.post(`${api}/auth/${existing ? 'login' : 'register'}`, {
    data: { email, password, ...(existing ? {} : { full_name: 'QA Reviewer' }) },
  });
  await expect(response).toBeOK();
  const { access_token: token } = await response.json();
  const headers = { Authorization: `Bearer ${token}` };
  if (!existing) {
    await expect(await page.request.put(`${api}/users/me/interests`, { headers, data: { interests: [] } })).toBeOK();
  }
  await page.addInitScript(value => localStorage.setItem('accessToken', value), token);
  return headers;
}

async function findResearcher(page, headers, name) {
  const response = await page.request.get(`${api}/researchers`, { headers, params: { q: name } });
  await expect(response).toBeOK();
  const [profile] = await response.json();
  expect(profile.name).toBe(name);
  return profile.id;
}

async function match(page) {
  await page.goto('/');
  await page.getByLabel('What do you want to research?').fill(idea);
  await page.getByRole('button', { name: 'Find collaborators' }).click();
  await expect(page.getByRole('heading', { name: 'Potential collaborators' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Skip' })).toBeVisible();
}

async function evidence(page, info, name) {
  const path = info.outputPath(`${name.replaceAll(' ', '-').toLowerCase()}.png`);
  await page.screenshot({ path, fullPage: true, animations: 'disabled' });
  await info.attach(name, {
    path,
    contentType: 'image/png',
  });
}

test('QA-18 search scope and ORCID discovery', async ({ page }, info) => {
  await signIn(page);
  await match(page);
  const scope = page.getByLabel('Search scope');
  await expect(scope).toHaveValue('all');
  await expect(page.getByText('2 to review')).toBeVisible();
  await evidence(page, info, 'QA-18 All Researchers');
  await scope.selectOption('local');
  await expect(page.getByText('1 to review')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'QA SDU Researcher' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'QA External Researcher' })).toHaveCount(0);
  await evidence(page, info, 'QA-18 SDU Only');
  await page.getByRole('button', { name: 'Skip' }).click();
  await expect(page.getByRole('heading', { name: 'No more matches to review' })).toBeVisible();
  await scope.selectOption('all');
  await expect(page.getByRole('heading', { name: 'QA External Researcher' })).toBeVisible();
  await page.goto('/researchers');
  await page.getByLabel('Topic or name').fill('machine learning');
  await page.getByRole('button', { name: 'Search ORCID' }).click();
  const external = page.getByRole('article').filter({ hasText: 'QA Discovered Researcher' });
  await expect(external.getByText('Oxford', { exact: true })).toBeVisible();
  await expect(external.getByText('ORCID profile', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Back to directory' }).click();
  await page.getByLabel('Topic or name').fill('provider unavailable');
  await page.getByRole('button', { name: 'Search ORCID' }).click();
  await expect(page.getByRole('alert')).toContainText('We couldn’t search ORCID');
  await expect(page.getByRole('link', { name: 'QA SDU Researcher' })).toBeVisible();
});

test('QA-19 save once and remove from the shortlist', async ({ page }, info) => {
  const headers = await signIn(page);
  const id = await findResearcher(page, headers, 'QA SDU Researcher');
  await page.goto(`/researchers/${id}`);
  await page.getByRole('button', { name: 'Save collaborator' }).click();
  await expect(page.getByText('QA SDU Researcher added to Saved.')).toBeVisible();
  await expect(await page.request.put(`${api}/researchers/${id}/decision`, {
    headers, data: { decision: 'connect' },
  })).toBeOK();
  await page.getByRole('link', { name: 'View saved' }).click();
  await expect(page.getByRole('link', { name: 'QA SDU Researcher' })).toHaveCount(1);
  await evidence(page, info, 'QA-19 Saved collaborator');
  await page.getByRole('button', { name: 'Remove from saved' }).click();
  await expect(page.getByText('Your saved collaborators will appear here.')).toBeVisible();
  await page.reload();
  await expect(page.getByText('Your saved collaborators will appear here.')).toBeVisible();
});

test('QA-20 send, accept or decline requests and reject duplicates', async ({ page, browser }, info) => {
  const reviewer = await signIn(page);
  const externalId = await findResearcher(page, reviewer, 'QA External Researcher');
  await page.goto(`/researchers/${externalId}`);
  await expect(page.getByText('In-app collaboration requests are available for researchers with a platform account.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Request collaboration' })).toHaveCount(0);
  const receiver = await browser.newPage();
  try {
    await signIn(receiver, member);
    for (const decision of ['Accept', 'Decline']) {
      const sender = await browser.newPage();
      try {
        const headers = await signIn(sender);
        const id = await findResearcher(sender, headers, 'QA SDU Researcher');
        const message = `Study machine learning evidence — ${decision} ${randomUUID().slice(0, 8)}`;
        await sender.goto(`/researchers/${id}`);
        await expect(sender.getByText('You can send a collaboration request without saving this researcher or sharing your email.')).toBeVisible();
        await sender.getByRole('button', { name: 'Request collaboration' }).click();
        const send = sender.getByRole('button', { name: 'Send request' });
        await expect(send).toBeDisabled();
        await sender.getByRole('textbox', { name: 'Tell them what you’d like to work on' }).fill(message);
        await send.click();
        await expect(sender.getByText('Collaboration request sent.')).toBeVisible();
        const duplicate = await sender.request.post(`${api}/collaboration-requests`, {
          headers, data: { researcher_id: id, message },
        });
        expect(duplicate.status()).toBe(409);
        const sent = await sender.request.get(`${api}/collaboration-requests`, { headers });
        await expect(sent).toBeOK();
        const [request] = await sent.json();
        const forbidden = await sender.request.put(`${api}/collaboration-requests/${request.id}`, {
          headers, data: { status: 'accepted' },
        });
        expect(forbidden.status()).toBe(404);
        await receiver.goto('http://localhost:5173/requests');
        const received = receiver.getByRole('article').filter({ hasText: message });
        await received.getByRole('button', { name: decision }).click();
        await expect(received.getByText(decision === 'Accept' ? 'Accepted' : 'Declined', { exact: true })).toBeVisible();
      } finally {
        await sender.close();
      }
    }
    await evidence(receiver, info, 'QA-20 Recipient decisions');
  } finally {
    await receiver.close();
  }
});

test('QA-21 academic links and contact sharing', async ({ page, browser }, info) => {
  const headers = await signIn(page);
  const id = await findResearcher(page, headers, 'QA SDU Researcher');
  await page.goto(`/researchers/${id}`);
  const email = page.getByRole('link', { name: `Email ${member}` });
  await expect(email).toHaveAttribute('href', `mailto:${member}`);
  await expect(page.getByRole('link', { name: 'ORCID profile' })).toHaveAttribute('href', 'https://orcid.org/0000-0002-1825-0097');
  await expect(page.getByRole('link', { name: 'Scopus author profile' })).toHaveAttribute('href', 'https://www.scopus.com/authid/detail.uri?authorId=123456789');
  await evidence(page, info, 'QA-21 Shared contact and academic links');
  const owner = await browser.newPage();
  try {
    const ownerHeaders = await signIn(owner, member);
    const profile = `${api}/users/me/profile`;
    const current = await owner.request.get(profile, { headers: ownerHeaders });
    await expect(current).toBeOK();
    const { name, institution, department, bio, areas, complementaryExpertise: expertise } = await current.json();
    const updateSharing = share => owner.request.put(profile, {
      headers: ownerHeaders,
      data: { name, institution, department, bio, areas, expertise, share_contact_email: share },
    });
    await expect(await updateSharing(false)).toBeOK();
    try {
      await page.reload();
      await expect(page.getByRole('link', { name: 'ORCID profile' })).toBeVisible();
      await expect(email).toHaveCount(0);
      await page.getByRole('button', { name: 'Request collaboration' }).click();
      await expect(page.getByRole('textbox', { name: 'Tell them what you’d like to work on' })).toBeVisible();
      await evidence(page, info, 'QA-21 Contact hidden');
    } finally {
      await expect(await updateSharing(true)).toBeOK();
    }
  } finally {
    await owner.close();
  }
});

test('QA-22 personalized recommendation history and empty state', async ({ page, browser }, info) => {
  await signIn(page);
  await match(page);
  await page.getByRole('button', { name: 'Save collaborator' }).click();
  await expect(page.getByText('1 to review')).toBeVisible();
  await page.getByRole('button', { name: 'Skip' }).click();
  await expect(page.getByRole('heading', { name: 'No more matches to review' })).toBeVisible();
  await page.goto('/history');
  await expect(page.getByText('Saved from Matches', { exact: true })).toBeVisible();
  await expect(page.getByText('Skipped', { exact: true })).toBeVisible();
  await evidence(page, info, 'QA-22 Save and Skip history');
  const other = await browser.newPage();
  try {
    await signIn(other);
    await other.goto('http://localhost:5173/history');
    await expect(other.getByText('Your history will appear after you review your first match.')).toBeVisible();
    await expect(other.getByRole('link', { name: 'Find collaborators' })).toBeVisible();
  } finally {
    await other.close();
  }
});

test('QA-23 links in the related researcher network and empty state', async ({ page }, info) => {
  const headers = await signIn(page);
  const id = await findResearcher(page, headers, 'QA SDU Researcher');
  const unrelated = await findResearcher(page, headers, 'QA Unrelated Researcher');
  await page.goto(`/researchers/${id}`);
  await page.getByRole('button', { name: 'Show related researchers' }).click();
  const network = page.locator('.research-network');
  await expect(network.getByText('Machine Learning', { exact: true })).toBeVisible();
  const related = network.getByRole('link', { name: 'QA External Researcher' });
  await expect(related).toBeVisible();
  await evidence(page, info, 'QA-23 Related researcher network');
  await related.click();
  await expect(page.getByRole('heading', { name: 'QA External Researcher' })).toBeVisible();
  await page.goto(`/researchers/${unrelated}`);
  await page.getByRole('button', { name: 'Show related researchers' }).click();
  await expect(network.getByText('No other researchers in the directory share a listed topic yet.')).toBeVisible();
});

test('QA-24 admin publication refresh, deduplication and provider failure', async ({ page, browser }, info) => {
  const headers = await signIn(page, 'qa-admin@sdu.edu.kz');
  const id = await findResearcher(page, headers, 'QA SDU Researcher');
  const unrelated = await findResearcher(page, headers, 'QA Unrelated Researcher');
  const reader = await browser.newPage();
  try {
    const readerHeaders = await signIn(reader);
    await reader.goto('http://localhost:5173/admin/refresh');
    await expect(reader).toHaveURL('http://localhost:5173/');
    const denied = await reader.request.post(`${api}/admin/academic-refresh/${id}`, { headers: readerHeaders });
    expect(denied.status()).toBe(403);
    await page.goto('/admin/refresh');
    const memberRow = page.getByRole('listitem').filter({ hasText: 'QA SDU Researcher' });
    for (let attempt = 0; attempt < 2; attempt++) {
      const [response] = await Promise.all([
        page.waitForResponse(result => result.url() === `${api}/admin/academic-refresh/${id}` && result.request().method() === 'POST'),
        memberRow.getByRole('button', { name: 'Refresh publications' }).click(),
      ]);
      expect(response.status()).toBe(200);
      await expect(page.getByRole('status')).toContainText('1 publication retrieved');
    }
    await expect(memberRow.getByText(/Last refreshed/)).toBeVisible();
    await evidence(page, info, 'QA-24 Successful refresh');
    await reader.goto(`http://localhost:5173/researchers/${id}`);
    await expect(reader.getByRole('heading', { name: '1 publication', exact: true })).toBeVisible();
    await expect(reader.getByText('Machine Learning for Clinical Records', { exact: true })).toHaveCount(1);
    const failingRow = page.getByRole('listitem').filter({ hasText: 'QA Unrelated Researcher' });
    await failingRow.getByRole('button', { name: 'Refresh publications' }).click();
    await expect(page.getByRole('alert')).toContainText('Existing publications are still available.');
    const unchanged = await reader.request.get(`${api}/researchers/${unrelated}`, { headers: readerHeaders });
    await expect(unchanged).toBeOK();
    expect((await unchanged.json()).publications.map(item => item.title)).toEqual(['QA Earlier Publication']);
    await evidence(page, info, 'QA-24 Provider failure');
  } finally {
    await reader.close();
  }
});
