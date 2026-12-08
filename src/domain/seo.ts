import { cache } from 'react';
import type { Query } from '@/shared/contracts';
import { resolvePublication } from './service';

const currentPublication = cache(() => resolvePublication());

export async function isIndexableEdition(publication?: string): Promise<boolean> {
  return !publication || publication === await currentPublication();
}

export async function isIndexableSection(query: Query): Promise<boolean> {
  const filtered = Object.keys(query).some(key =>
    key !== 'publication' && !key.startsWith('utm_') && key !== 'gclid');
  return !filtered && await isIndexableEdition(query.publication);
}
