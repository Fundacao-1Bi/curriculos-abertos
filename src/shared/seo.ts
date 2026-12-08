import type { Metadata } from 'next';

export const SITE_ORIGIN = 'https://curriculos-abertos.fundacao1bi.com.br';
export const SITE_NAME = process.env.NEXT_PUBLIC_PRODUCT_NAME ?? 'Currículos Abertos';

export const noIndex: Metadata['robots'] = { index: false, follow: true };

export function pageMetadata(
  path: string,
  title: string,
  description: string,
  indexable = true,
): Metadata {
  return {
    title: path === '/' ? { absolute: title } : title,
    description,
    ...(indexable ? { alternates: { canonical: path } } : { robots: noIndex }),
    openGraph: {
      type: 'website',
      siteName: SITE_NAME,
      locale: 'pt_BR',
      title: path === '/' ? title : `${title} · ${SITE_NAME}`,
      description,
      ...(indexable ? { url: path } : {}),
    },
  };
}

export function descriptionExcerpt(text: string): string {
  const description = text.replace(/\s+/gu, ' ').trim();
  if (description.length <= 160) return description;
  const clipped = description.slice(0, 157);
  const boundary = clipped.lastIndexOf(' ');
  return (boundary > 110 ? clipped.slice(0, boundary) : clipped) + '…';
}
