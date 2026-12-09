import { test, expect, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mkdir, readFile } from 'node:fs/promises';
import { join } from 'node:path';

type State = {
  publication: string;
  publication_sha256: string;
  uf_path: string;
  search_path: string;
  learning_id: string;
  learning_code: string | null;
  learning_text: string;
  source_id: string;
  source_title: string;
  curriculum_path: string;
  curriculum_title: string;
  long_text_length: number;
  source_ids: string[];
  source_titles: string[];
};

async function accessibility(page: Page) {
  const result = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22a', 'wcag22aa'])
    .analyze();
  expect(
    result.violations.map((violation) => ({
      id: violation.id,
      impact: violation.impact,
      targets: violation.nodes.map((node) => node.target),
    })),
  ).toEqual([]);
  return { violations: result.violations.length, passes: result.passes.length };
}

test('portal SP: catálogo, estrutura, aprendizagem, fontes, busca, teclado, acessibilidade e URL persistente', async ({ page }, testInfo) => {
  const saved = JSON.parse(await readFile(process.env.SP_BROWSER_STATE_FILE!, 'utf8')) as State;
  const base = new URL('/', process.env.TEST_BASE_URL!).origin;
  const artifactDir = process.env.SP_BROWSER_ARTIFACT_DIR!;
  await mkdir(artifactDir, { recursive: true });
  const screenshot = (name: string) => join(artifactDir, `${testInfo.project.name}-${name}.png`);
  const errors: string[] = [];
  const failedRequests: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('requestfailed', (request) => {
    const reason = request.failure()?.errorText;
    if (reason && !reason.includes('ERR_ABORTED')) {
      failedRequests.push(`${request.method()} ${new URL(request.url()).pathname}: ${reason}`);
    }
  });
  testInfo.annotations.push(
    { type: 'publication', description: saved.publication },
    { type: 'scope', description: 'SP public portal; desktop/mobile' },
    { type: 'reviewer_type', description: 'automated_browser' },
  );

  await page.goto(new URL(`/?publication=${encodeURIComponent(saved.publication)}`, base).toString());
  const homeSearch = page.getByRole('search');
  await expect(homeSearch.getByRole('button', { name: 'Buscar' })).toBeVisible();
  await expect(homeSearch.locator('input[name="publication"]')).toHaveValue(saved.publication);
  const homeA11y = await accessibility(page);
  await page.screenshot({ path: screenshot('catalog') });

  const spLink = page.getByRole('region', { name: 'Currículos por estado' }).getByRole('link', { name: 'São Paulo', exact: true });
  await expect(spLink).toHaveAttribute('href', saved.uf_path);
  await expect(spLink).toBeVisible();
  await spLink.focus();
  expect(await spLink.evaluate((element) => element === document.activeElement)).toBe(true);
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL((url) => url.pathname === '/ufs/SP' && url.searchParams.get('publication') === saved.publication);
  await expect(page.getByRole('heading', { name: 'São Paulo', exact: true })).toBeVisible();
  const sourcesLink = page.getByRole('link', { name: 'Consultar 5 fontes (São Paulo)', exact: true });
  await expect(sourcesLink).toBeVisible();
  const sourcesUrl = new URL((await sourcesLink.getAttribute('href'))!, base);
  expect(sourcesUrl.pathname).toBe('/fontes');
  expect(sourcesUrl.searchParams.get('uf')).toBe('SP');
  expect(sourcesUrl.searchParams.get('publication')).toBe(saved.publication);
  const ufA11y = await accessibility(page);
  await page.screenshot({ path: screenshot('uf') });

  await page.goto(new URL(saved.curriculum_path, base).toString());
  await expect(page.getByRole('heading', { name: saved.curriculum_title, exact: true })).toBeVisible();
  const pinnedSearch = page.getByRole('link', { name: 'Buscar neste currículo' });
  await expect(pinnedSearch).toBeVisible();
  expect(new URL((await pinnedSearch.getAttribute('href'))!, base).searchParams.get('publication')).toBe(saved.publication);
  const structureSearch = page.getByRole('searchbox', { name: 'Buscar na estrutura' });
  if (await structureSearch.count()) {
    await structureSearch.fill('');
    await structureSearch.focus();
    await page.keyboard.press('Tab');
    expect(await page.evaluate(() => document.activeElement?.tagName)).not.toBe('BODY');
  }
  const curriculumA11y = await accessibility(page);
  await page.screenshot({ path: screenshot('structure') });

  const generalSearch = `/buscar?publication=${encodeURIComponent(saved.publication)}&uf=SP&stage=EF&limit=5`;
  await page.goto(new URL(generalSearch, base).toString());
  await expect(page.getByRole('search').getByLabel('Etapa', { exact: true })).toHaveValue('EF');
  const next = page.getByRole('link', { name: /Próxima/ });
  await expect(next).toBeVisible();
  await next.focus();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL((url) => url.searchParams.get('page') === '2');
  expect(new URL(page.url()).searchParams.get('publication')).toBe(saved.publication);
  expect(new URL(page.url()).searchParams.get('uf')).toBe('SP');
  expect(new URL(page.url()).searchParams.get('stage')).toBe('EF');
  for (const card of await page.locator('.learning-card').all()) await expect(card).toContainText('São Paulo');
  const paginationA11y = await accessibility(page);
  await page.screenshot({ path: screenshot('pagination') });

  await page.goto(new URL(saved.search_path, base).toString());
  await expect(page.getByRole('searchbox', { name: 'Código, trecho ou tema' })).toHaveValue(saved.learning_text.trim().slice(0, 80));
  const searchUrl = new URL(page.url());
  expect(searchUrl.searchParams.get('publication')).toBe(saved.publication);
  expect(searchUrl.searchParams.get('uf')).toBe('SP');
  expect(searchUrl.searchParams.get('source_id')).toBe(saved.source_id);
  const itemLink = page.locator(`a[href^="/aprendizagens/${encodeURIComponent(saved.learning_id)}"]`).first();
  await expect(itemLink).toBeVisible();
  await itemLink.click();
  await expect(page).toHaveURL((url) => url.pathname === `/aprendizagens/${encodeURIComponent(saved.learning_id)}` && url.searchParams.get('publication') === saved.publication);
  await expect(page.locator('.detail-text').first()).toHaveText(saved.learning_text);
  await expect(page.locator('.evidence-list .evidence').first()).toContainText(saved.source_title);
  expect(await page.locator('.evidence-list .evidence').count()).toBeGreaterThan(0);
  const learningA11y = await accessibility(page);
  await page.screenshot({ path: screenshot('learning-evidence') });

  await page.goto(new URL(`/fontes?publication=${encodeURIComponent(saved.publication)}&uf=SP#${encodeURIComponent(saved.source_id)}`, base).toString());
  await expect(page.getByRole('heading', { level: 1, name: /Fontes/i })).toBeVisible();
  for (const title of saved.source_titles) await expect(page.locator('main')).toContainText(title);
  await expect(page.locator(`#${saved.source_id}`)).toContainText(saved.source_title);
  const sourceA11y = await accessibility(page);
  await page.screenshot({ path: screenshot('sources') });

  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 2), 'Mobile/tablet layout must not force page-level horizontal scrolling').toBe(true);
  expect(errors).toEqual([]);
  expect(failedRequests).toEqual([]);
  testInfo.annotations.push(
    { type: 'a11y', description: JSON.stringify({ home: homeA11y, uf: ufA11y, curriculum: curriculumA11y, pagination: paginationA11y, learning: learningA11y, sources: sourceA11y }) },
    { type: 'page_errors', description: JSON.stringify(errors) },
    { type: 'failed_requests', description: JSON.stringify(failedRequests) },
  );
});
