import { pool } from '@/db/client';
import { listCurricula, resolvePublication } from '@/domain/service';
import { UFS } from '@/shared/contracts';
import { SITE_ORIGIN } from '@/shared/seo';

export const dynamic = 'force-dynamic';

const publicPaths = [
  '/', '/analises', '/contribuir', '/desenvolvedores',
  '/downloads', '/ensino-medio', '/fontes', '/publicacoes',
];

export async function GET() {
  try {
    const publication = await resolvePublication();
    const [curricula, nationalItems] = await Promise.all([
      listCurricula({ publication }),
      pool.query<{ id: string }>(`
        SELECT id FROM items
        WHERE publication_id = $1 AND uf = 'BR'
          AND kind IN ('habilidade', 'objetivo_aprendizagem')
          AND NULLIF(btrim(code), '') IS NOT NULL AND btrim(text) <> ''
        ORDER BY id`, [publication]),
    ]);
    const paths = new Set([
      ...publicPaths,
      ...Object.keys(UFS).map(uf => `/ufs/${uf}`),
      ...curricula.data.map(({ id }) => `/curriculos/${encodeURIComponent(id)}`),
      ...nationalItems.rows.map(({ id }) => `/aprendizagens/${encodeURIComponent(id)}`),
    ]);
    const entries = Array.from(paths, path => `<url><loc>${new URL(path, SITE_ORIGIN).href}</loc></url>`);

    return new Response([
      '<?xml version="1.0" encoding="UTF-8"?>',
      '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
      ...entries,
      '</urlset>',
    ].join('\n'), {
      headers: {
        'Content-Type': 'application/xml; charset=utf-8',
        'Cache-Control': 'public, max-age=300, stale-while-revalidate=1800',
      },
    });
  } catch (error) {
    console.error('Falha ao gerar o sitemap do catálogo.', error);
    return new Response('Sitemap temporariamente indisponível.', {
      status: 503,
      headers: { 'Cache-Control': 'no-store', 'Retry-After': '300' },
    });
  }
}
