import type { Query } from '../shared/contracts';

/** The territory overview is identified by its UF and publication. */
export function ufDetailQuery(query: Query, uf: string, publication?: string): Query {
 return { uf, publication: publication ?? query.publication };
}
