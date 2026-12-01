/** Keep the rendered publication stable while preserving all filters and the fragment. */
export function publicationShareUrl(currentUrl: string, publication: string): string {
  const url = new URL(currentUrl);
  url.searchParams.set('publication', publication);
  return url.href;
}
