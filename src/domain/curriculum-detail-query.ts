import type { Query } from '../shared/contracts';

/** Identify a curriculum by its publication and ID, not by the referring search. */
export function curriculumDetailQueries(query: Query, id: string, publication?: string) {
 const selectedPublication = publication ?? query.publication;
 return {
  identity: { publication: selectedPublication },
  scope: { publication: selectedPublication, curriculum: id },
 };
}
