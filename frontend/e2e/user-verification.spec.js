import { test, expect } from '@playwright/test';
import fs from 'node:fs';

const api = 'http://127.0.0.1:8011/api';
const password = 'TestPassword123!';

async function register(request, email, fullName) {
  return request.post(`${api}/auth/register`, {
    data: { full_name: fullName, email, password },
  });
}

test.beforeAll(async ({ request }) => {
  await expect.poll(async () => (await request.get('http://127.0.0.1:8011/health')).status()).toBe(200);
});

test('login page, invalid login, registration, refresh, logout, and protected access', async ({ page, request }) => {
  const suffix = `${Date.now()}`;
  const email = `e2e_${suffix}@example.com`;

  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Sign In' })).toBeVisible();

  await page.getByPlaceholder('student@university.edu').fill('bad-email');
  await page.locator('input[type="password"]').fill('123');
  await page.getByRole('button', { name: 'Sign In to LearnLens' }).click();
  await expect(page.getByText(/valid email address/i)).toBeVisible();

  await page.getByRole('button', { name: /Create an Account/i }).click();
  await expect(page.getByRole('heading', { name: 'Create Account' })).toBeVisible();

  await page.getByPlaceholder('Alex Mercer').fill('E2E Test User');
  await page.getByPlaceholder('student@university.edu').fill(email);
  const passwordInputs = page.locator('input[type="password"]');
  await passwordInputs.nth(0).fill(password);
  await passwordInputs.nth(1).fill(password);
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: /Create Free Account/i }).click();

  await expect(page.getByText('LearnLens AI').first()).toBeVisible();
  await expect(page.getByRole('button', { name: 'Dashboard' })).toBeVisible();

  await page.reload();
  await expect(page.getByRole('button', { name: 'Dashboard' })).toBeVisible();

  const duplicate = await register(request, email, 'Duplicate User');
  expect(duplicate.status()).toBe(409);

  await page.getByRole('button', { name: 'Log Out' }).click();
  await expect(page.getByRole('heading', { name: 'Sign In' })).toBeVisible();

  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Sign In' })).toBeVisible();
});

test('dashboard and upload validation remain usable and show clear errors', async ({ page, request }) => {
  const suffix = `${Date.now()}`;
  const email = `upload_${suffix}@example.com`;
  const unauthorizedApiResponses = [];
  page.on('response', (response) => {
    if (response.status() === 401 && new URL(response.url()).pathname.startsWith('/api/')) {
      unauthorizedApiResponses.push(response.url());
    }
  });
  const registration = await register(request, email, 'Upload Test User');
  expect(registration.status()).toBe(201);
  const token = (await registration.json()).access_token;

  await page.addInitScript(({ token }) => {
    localStorage.setItem('learnlens_token', token);
  }, { token });
  await page.goto('/');
  await expect(page.getByRole('button', { name: 'Dashboard' })).toBeVisible();
  await expect(page.getByText(/No videos uploaded yet/i)).toBeVisible();
  await page.waitForTimeout(500);
  expect(unauthorizedApiResponses).toEqual([]);

  await page.getByRole('button', { name: 'Upload Video' }).click();
  await expect(page.getByRole('heading', { name: 'Upload Video' })).toBeVisible();

  const input = page.locator('input[type="file"]');
  await input.setInputFiles({
    name: 'invalid.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('not a video'),
  });
  await expect(page.getByText(/Invalid file type/i)).toBeVisible();
});

test('quiz generation shows insufficient-evidence errors and recovers on success', async ({ page, request }) => {
  const email = `quiz_${Date.now()}@example.com`;
  const registration = await register(request, email, 'Quiz Test User');
  expect(registration.status()).toBe(201);
  const token = (await registration.json()).access_token;
  let generationAttempts = 0;
  const generatedQuestion = {
    id: 1,
    video_id: 987,
    question: 'Which fact is stated in the lecture?',
    options: [
      { id: 'A', text: 'The lecture presents the first fact.' },
      { id: 'B', text: 'A distinct alternative.' },
      { id: 'C', text: 'Another distinct alternative.' },
      { id: 'D', text: 'A final distinct alternative.' },
    ],
    correct_answer: 'A',
    explanation: 'This answer is supported by the source excerpt.',
    source_transcript: 'The lecture presents the first fact.',
    timestamp: '00:15',
    question_type: 'conceptual',
    created_at: new Date().toISOString(),
  };

  await page.route('**/api/videos', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify([{ id: 987, title: 'Quiz Test Lecture', status: 'Completed' }]),
    });
  });
  await page.route('**/api/videos/987/quizzes', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(generationAttempts > 1 ? [generatedQuestion] : []),
    });
  });
  await page.route('**/api/videos/987/quizzes/generate*', async (route) => {
    generationAttempts += 1;
    if (generationAttempts === 1) {
      await route.fulfill({
        status: 422,
        contentType: 'application/json',
        body: JSON.stringify({
          detail: 'There is not enough distinct, timestamped transcript or slide evidence to generate a grounded quiz.',
        }),
      });
      return;
    }

    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify([generatedQuestion]),
    });
  });
  await page.addInitScript(({ storedToken }) => {
    localStorage.setItem('learnlens_token', storedToken);
  }, { storedToken: token });

  await page.goto('/');
  await expect(page.getByRole('button', { name: 'Dashboard' })).toBeVisible();
  await page.getByRole('button', { name: 'Quiz Generator' }).click();
  await expect(page.getByRole('heading', { name: 'Lecture Quiz Generator' })).toBeVisible();

  await page.getByRole('button', { name: 'Create Quiz' }).click();
  await expect(page.getByText(/not enough distinct, timestamped transcript or slide evidence/i)).toBeVisible();
  await expect(page.getByRole('button', { name: 'Create Quiz' })).toBeEnabled();

  await page.getByRole('button', { name: 'Create Quiz' }).click();
  await expect(page.getByRole('heading', {
    name: 'Which fact is stated in the lecture?',
    exact: true,
  })).toBeVisible();
  await expect(page.getByRole('button', {
    name: /The lecture presents the first fact/,
  })).toBeVisible();
  expect(generationAttempts).toBe(2);
});

test('real MP4 upload and library persistence', async ({ page, request }) => {
  const suffix = `${Date.now()}`;
  const email = `video_${suffix}@example.com`;
  const registration = await register(request, email, 'Video Test User');
  expect(registration.status()).toBe(201);
  const token = (await registration.json()).access_token;
  const mediaResponses = [];
  page.on('response', (response) => {
    const url = new URL(response.url());
    if (url.pathname.includes('/frames/') && url.pathname.endsWith('/image')) {
      mediaResponses.push({
        status: response.status(),
        contentType: response.headers()['content-type'],
      });
    }
  });

  await page.addInitScript(({ token }) => {
    localStorage.setItem('learnlens_token', token);
  }, { token });
  await page.goto('/');
  await page.getByRole('button', { name: 'Upload Video' }).click();

  const sample = '../backend/data/uploads/lecture_ml_intro.mp4';
  const input = page.locator('input[type="file"]');
  await input.setInputFiles({
    name: 'lecture_ml_intro.mp4',
    mimeType: 'video/mp4',
    buffer: fs.readFileSync(sample),
  });
  await expect(page.getByText('lecture_ml_intro.mp4')).toBeVisible();
  const uploadResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return response.request().method() === 'POST' && url.pathname === '/api/videos/upload';
  });
  await page.getByRole('button', { name: /Extract & Process/i }).click();
  const uploadResponse = await uploadResponsePromise;
  expect(uploadResponse.status()).toBe(201);
  const uploadedVideo = await uploadResponse.json();
  await expect(page.getByText(/Lecture/i).first()).toBeVisible({ timeout: 30_000 });

  await expect.poll(async () => {
    const framesResponse = await request.get(`${api}/videos/${uploadedVideo.id}/frames`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!framesResponse.ok()) return 0;
    return (await framesResponse.json()).length;
  }, { timeout: 30_000 }).toBeGreaterThan(0);

  const framesTab = page.getByRole('button', { name: /Video Frames \(\d+\)/ });
  await framesTab.waitFor({ state: 'visible', timeout: 30_000 });
  await framesTab.click();
  await expect(page.getByText('Extracted Lecture Frames')).toBeVisible();
  await expect.poll(() => page.locator('img[alt^="Frame at"]').evaluateAll((images) =>
    images.filter((image) => image.complete && image.naturalWidth > 0).length
  ), { timeout: 30_000 }).toBeGreaterThan(0);
  expect(mediaResponses.some((response) =>
    response.status === 200 && response.contentType?.startsWith('image/jpeg')
  )).toBe(true);

  await page.reload();
  await page.getByRole('button', { name: 'Dashboard' }).click();
  await expect(page.getByText(/lecture/i).first()).toBeVisible({ timeout: 30_000 });
});

test('direct API rejects protected resources and cross-user video access', async ({ request }) => {
  const suffix = `${Date.now()}`;
  const emailA = `isolation_a_${suffix}@example.com`;
  const emailB = `isolation_b_${suffix}@example.com`;

  const regA = await register(request, emailA, 'Isolation A');
  const regB = await register(request, emailB, 'Isolation B');
  expect(regA.status()).toBe(201);
  expect(regB.status()).toBe(201);

  const tokenA = (await regA.json()).access_token;
  const tokenB = (await regB.json()).access_token;

  const unauthorized = await request.get(`${api}/auth/me`);
  expect(unauthorized.status()).toBe(401);

  const videosA = await request.get(`${api}/videos`, {
    headers: { Authorization: `Bearer ${tokenA}` },
  });
  const videosB = await request.get(`${api}/videos`, {
    headers: { Authorization: `Bearer ${tokenB}` },
  });
  expect(videosA.status()).toBe(200);
  expect(videosB.status()).toBe(200);

  const uploadedA = await request.post(`${api}/videos/upload`, {
    headers: { Authorization: `Bearer ${tokenA}` },
    multipart: {
      file: {
        name: 'isolation-test.mp4',
        mimeType: 'video/mp4',
        buffer: fs.readFileSync('../backend/data/uploads/lecture_ml_intro.mp4'),
      },
      frame_interval: '10',
    },
  });
  expect(uploadedA.status()).toBe(201);

  const videoId = (await uploadedA.json()).id;
  for (const resource of ['', '/notes', '/quizzes']) {
    const crossUser = await request.get(`${api}/videos/${videoId}${resource}`, {
      headers: { Authorization: `Bearer ${tokenB}` },
    });
    expect([403, 404]).toContain(crossUser.status());
  }
});

test('an API 401 expires the browser session and stops further protected requests', async ({ page, request }) => {
  const email = `expired_${Date.now()}@example.com`;
  const registration = await register(request, email, 'Expired Session User');
  expect(registration.status()).toBe(201);
  const token = (await registration.json()).access_token;
  let protectedRequests = 0;

  await page.addInitScript(({ storedToken }) => {
    localStorage.setItem('learnlens_token', storedToken);
  }, { storedToken: token });

  const initialVideosResponse = page.waitForResponse((response) =>
    response.request().method() === 'GET' &&
    new URL(response.url()).pathname === '/api/videos' &&
    response.status() === 200
  );
  await page.goto('/');
  await expect(page.getByRole('button', { name: 'Dashboard' })).toBeVisible();
  await initialVideosResponse;

  await page.getByRole('complementary').getByRole('button', {
    name: 'AI Assistant',
    exact: true,
  }).click();
  await expect(page.getByRole('heading', { name: 'AI Assistant' })).toBeVisible();

  await page.route('**/api/videos', async (route) => {
    protectedRequests += 1;
    await route.fulfill({
      status: 401,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'Invalid or expired token' }),
    });
  });
  await page.getByRole('complementary').getByRole('button', {
    name: 'Dashboard',
    exact: true,
  }).click();
  await expect(page.getByRole('heading', { name: 'Sign In' })).toBeVisible();
  await expect.poll(() => page.evaluate(() => localStorage.getItem('learnlens_token'))).toBeNull();

  const requestCountAfterLogout = protectedRequests;
  await page.waitForTimeout(500);
  expect(protectedRequests).toBe(requestCountAfterLogout);
});

test('responsive layouts do not create horizontal overflow', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Sign In' })).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);

  await page.setViewportSize({ width: 768, height: 1024 });
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Sign In' })).toBeVisible();
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Sign In' })).toBeVisible();
});
